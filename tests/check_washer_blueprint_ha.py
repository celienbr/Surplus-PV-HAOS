"""Offline test through the real HA 2026.12 script engine and template environment."""
import asyncio
from types import MappingProxyType
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.components.script.config import SCRIPT_ENTITY_SCHEMA
from homeassistant.core import HomeAssistant, Context
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.helpers.script import Script
from homeassistant.helpers import entity_registry, device_registry
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml_dict

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT/'haos_diagnostic/blueprints/lave_linge_surplus.yaml'
ENTITY_MAP = dict(
    appliance='demo_washer', selected='select.lave_linge_programme_selectionne',
    operation='sensor.lave_linge_etat', connected='binary_sensor.lave_linge_connectivite',
    remote_start='binary_sensor.lave_linge_demarrage_a_distance',
    remote_control='binary_sensor.lave_linge_controle_a_distance',
    programme_duration='number.lave_linge_delai_avant_la_fin',
    grid_import='sensor.gplugk_z_pi', grid_export='sensor.gplugk_z_po',
)
START = datetime(2026,12,6,15,12,50,tzinfo=ZoneInfo('Europe/Zurich'))


def replace_only_delay(actions):
    for a in actions:
        if 'delay' in a:
            assert a == {'delay':'00:00:10'}
            a.clear()
            a['action'] = 'spv_fixture.advance_clock'
        for k in ('repeat','then','else'):
            if k in a:
                replace_only_delay(a[k]['sequence'] if k=='repeat' else a[k])


async def scenario(name, strategy, expect_at, *, dry=False, finish='2026-12-06 18:00:00',
                   pv=lambda seconds:'0.5', setup=None, hook=None, start=START, same=True,
                   duration=None, duration_unit='s', age_seconds=0, manual=150, duration_same=True):
    ts = start
    calls = []
    with TemporaryDirectory() as tmp:
        hass = HomeAssistant(tmp)
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        device_registry.async_setup(hass)
        await device_registry.async_load(hass, load_empty=True)
        await entity_registry.async_load(hass, load_empty=True)
        fake = ConfigEntry(domain='home_connect',title='Fixture',data={},options={},source='ignore',
            unique_id='fake',version=1,minor_version=1,discovery_keys=MappingProxyType({}),subentries_data=[])
        await hass.config_entries.async_add(fake)
        dr = device_registry.async_get(hass)
        dev, other = (dr.async_get_or_create(config_entry_id=fake.entry_id,
                      identifiers={('home_connect', k)},name=k).id for k in ('washer', 'other'))
        er = entity_registry.async_get(hass)
        for k in ('selected','operation','connected','remote_start','remote_control','programme_duration'):
            domain, object_id = ENTITY_MAP[k].split('.')
            ent = er.async_get_or_create(domain, 'home_connect', object_id, suggested_object_id=object_id,
                device_id=other if (k=='remote_start' and not same) or (k=='programme_duration' and not duration_same) else dev)
            assert ent.entity_id == ENTITY_MAP[k]
        b = Blueprint(load_yaml_dict(FILE),expected_domain='script',schema=BLUEPRINT_SCHEMA)
        inst = BlueprintInputs(b, {'use_blueprint': {'path':FILE.name,
            'input':{**ENTITY_MAP,'appliance':dev,'stable_minutes':1,'expiry_minutes':10,'simulate':dry}}})
        inst.validate()
        conf = inst.async_substitute()
        replace_only_delay(conf['sequence'])
        parsed = SCRIPT_ENTITY_SCHEMA(conf)
        begin = ts

        def sample():
            elapsed=(ts-begin).total_seconds()
            hass.states.async_set(ENTITY_MAP['grid_import'],'0.0',{'unit_of_measurement':'kW'},timestamp=ts.timestamp())
            val=pv(elapsed)
            if val is not None:
                hass.states.async_set(ENTITY_MAP['grid_export'],val,{'unit_of_measurement':'kW'},timestamp=ts.timestamp())

        def advance(_):
            nonlocal ts
            ts += timedelta(seconds=10)
            if hook:
                hook(hass,(ts-begin).total_seconds())
            sample()

        def capture(call):
            assert dict(call.data)=={'device_id':dev}
            calls.append(int((ts-begin).total_seconds()))

        with patch.object(dt_util,'now',lambda *_:ts):
            for key,val in {'selected':'mix','operation':'ready','connected':'on','remote_start':'on','remote_control':'on'}.items():
                hass.states.async_set(ENTITY_MAP[key],val,timestamp=ts.timestamp())
            if duration is not None:
                hass.states.async_set(ENTITY_MAP['programme_duration'],str(duration),
                    {'unit_of_measurement':duration_unit},timestamp=ts.timestamp()-age_seconds)
            if setup:
                setup(hass)
            sample()
            hass.services.async_register('home_connect','start_selected_program',capture)
            hass.services.async_register('spv_fixture','advance_clock',advance)
            script = Script(hass,parsed['sequence'],'Offline washer test','script',
                            script_mode='single')
            try:
                fields={'strategy':strategy,'finish_at':finish,'margin_minutes':15,'dry_run':False,'appliance_id':'wrong'}
                if manual is not None:
                    fields['cycle_minutes']=manual
                await script.async_run(fields, context=Context())
            except Exception as exc:
                if not (name in {'too late','ambiguous time'} and 'Horaire impossible' in str(exc)) and not (name.startswith('invalid duration') and 'Durée indisponible' in str(exc)):
                    raise
            assert calls == expect_at,(name,calls,expect_at)
            await hass.async_block_till_done()
        print(name, 'OK', calls)


async def main():
    await scenario('stable surplus','solar_only',[60],pv=lambda _:'2.7')
    await scenario('surplus before deadline','deadline',[60],pv=lambda _:'2.7')
    await scenario('grid fallback at 15:15','deadline',[130])
    await scenario('meter unavailable at cutoff','deadline',[130],pv=lambda _:'unavailable')
    await scenario('dry run at cutoff','deadline',[],dry=True)
    await scenario('dry run on surplus','solar_only',[],dry=True,pv=lambda _:'2.7')
    await scenario('solar only never falls back','solar_only',[])
    await scenario('stale gPlugK prevents solar start','solar_only',[],pv=lambda t:'2.7' if t==0 else None)
    await scenario('stability resets after gap','solar_only',[100],pv=lambda t:'2.7' if t!=30 else 'unavailable')
    await scenario('revoked remote authorization','deadline',[],hook=lambda h,t:h.states.async_set(ENTITY_MAP['remote_start'],'off') if t==120 else None)
    await scenario('selected programme changed','deadline',[],hook=lambda h,t:h.states.async_set(ENTITY_MAP['selected'],'wool') if t==120 else None)
    await scenario('wrong appliance','deadline',[],same=False)
    await scenario('already running','deadline',[],setup=lambda h:h.states.async_set(ENTITY_MAP['operation'],'run'))
    await scenario('too late','deadline',[],finish='2026-12-06 17:00:00')
    early=START.replace(hour=13,minute=56,second=50)
    await scenario('automatic 13560 sec, fallback at 13:59','deadline',[130],manual=None,duration=13560,start=early)
    await scenario('explicit manual duration takes priority','deadline',[130],duration=13560)
    await scenario('invalid duration missing','deadline',[],manual=None)
    await scenario('invalid duration zero','deadline',[],manual=None,duration=0,start=early)
    await scenario('invalid duration wrong unit','deadline',[],manual=None,duration=226,duration_unit='min',start=early)
    await scenario('invalid duration stale programme','deadline',[],manual=None,duration=13560,age_seconds=1,start=early)
    await scenario('invalid duration wrong appliance','deadline',[],manual=None,duration=13560,duration_same=False,start=early)
    await scenario('duration changed while waiting','deadline',[],manual=None,duration=13560,start=early,
                   hook=lambda h,t:h.states.async_set(ENTITY_MAP['programme_duration'],'13800',{'unit_of_measurement':'s'},timestamp=early.timestamp()+t) if t==120 else None)
    await scenario('ambiguous time','deadline',[],finish='2026-10-25 02:30:00',
                   start=datetime(2026,10,24,20,0,tzinfo=ZoneInfo('Europe/Zurich')))


if __name__=='__main__':
    asyncio.run(main())
