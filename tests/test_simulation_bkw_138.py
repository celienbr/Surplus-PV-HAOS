import io
import json
import unittest
from email.message import Message
from haos_diagnostic.app.simulation import bkw

class Response(io.BytesIO):
    def __init__(self, content, kind='application/json', status=200):
        super().__init__(content)
        self.status=status
        self.headers=Message()
        self.headers['Content-Type']=kind
class Opener:
    def __init__(self, response): self.response=response; self.called=False
    def open(self, request, timeout):
        self.called=True
        assert request.full_url==bkw.ENDPOINT and request.method=='GET' and timeout==5
        return self.response
class BkwTests(unittest.TestCase):
    def test_disabled(self):
        o=Opener(Response(b'{}'))
        with self.assertRaises(bkw.BkwError): bkw.fetch(opener=o)
        self.assertFalse(o.called)
    def test_fake_data_and_negative(self):
        data={'prices':[{'feed_in':[{'value':-0.02}]}]}
        o=Opener(Response(json.dumps(data).encode()))
        self.assertEqual(bkw.fetch(enabled=True,opener=o),data)
        self.assertTrue(o.called)
    def test_invalid_responses(self):
        for response in [Response(b'{'),Response(b'{}'),Response(b'{"prices":NaN}'),Response(b'{}','text/html'),Response(b'x'*(bkw.MAX_RESPONSE+1)),Response(b'{}',status=500)]:
            with self.assertRaises(bkw.BkwError): bkw.fetch(enabled=True,opener=Opener(response))

if __name__=='__main__': unittest.main()

class DayValidation(unittest.TestCase):
    def make(self, day):
        from datetime import datetime, time, timedelta, timezone
        from zoneinfo import ZoneInfo
        z=ZoneInfo('Europe/Zurich');a=datetime.combine(day,time.min,z).astimezone(timezone.utc);end=datetime.combine(day+timedelta(days=1),time.min,z).astimezone(timezone.utc);p=[]
        while a<end:
            b=a+timedelta(minutes=15);p.append({'start_timestamp':a.isoformat(),'end_timestamp':b.isoformat(),'feed_in':[{'unit':'CHF/kWh','value':-.02}]});a=b
        return {'publication_timestamp':'2026-01-01T00:00:00Z','prices':p}
    def test_dst_and_missing(self):
        from datetime import date,datetime,timezone
        for d,n in [(date(2027,3,28),92),(date(2027,10,31),100),(date(2027,1,2),96)]:
            p=self.make(d);r=bkw.validate_day(p,d,datetime(2028,1,1,tzinfo=timezone.utc));self.assertEqual((r['expected'],r['available'],r['missing']),(n,n,0));self.assertTrue(r['complete']);self.assertEqual(next(iter(r['slots'].values()))['value'],-.02)
            p['prices'].pop();r=bkw.validate_day(p,d,datetime(2028,1,1,tzinfo=timezone.utc));self.assertFalse(r['complete']);self.assertEqual(r['missing'],1)
    def test_bad_data(self):
        from datetime import date,datetime,timezone
        d=date(2027,1,2);at=datetime(2028,1,1,tzinfo=timezone.utc)
        for kind in ('duplicate','unit','naive','future','badvalue'):
            p=self.make(d)
            if kind=='duplicate':p['prices'].append(p['prices'][0])
            if kind=='unit':p['prices'][0]['feed_in'][0]['unit']='EUR/MWh'
            if kind=='naive':p['prices'][0]['start_timestamp']='2027-01-01T23:00:00'
            if kind=='future':p['publication_timestamp']='2029-01-01T00:00:00Z'
            if kind=='badvalue':p['prices'][0]['feed_in'][0]['value']=float('nan')
            with self.subTest(kind=kind), self.assertRaises(bkw.BkwError):bkw.validate_day(p,d,at)

class DiagnosticsTests(unittest.TestCase):
    def test_sanitized_failures(self):
        import socket, ssl
        from urllib.error import URLError, HTTPError
        class Broken:
            def __init__(self,error): self.error=error
            def open(self,*args,**kwargs): raise self.error
        for failure,code in [(URLError(socket.gaierror('private detail')),'dns_error'),(URLError(ssl.SSLError('private detail')),'tls_error'),(URLError(TimeoutError('private detail')),'timeout'),(HTTPError('https://example.invalid/secret',503,'sensitive',{},None),'http_error'),(OSError('private detail'),'network_error')]:
            with self.subTest(code=code):
                with self.assertRaises(bkw.BkwError) as caught:bkw.fetch(enabled=True,opener=Broken(failure))
                self.assertEqual(caught.exception.code,code);self.assertNotIn('private detail',str(caught.exception));self.assertNotIn('secret',str(caught.exception))
