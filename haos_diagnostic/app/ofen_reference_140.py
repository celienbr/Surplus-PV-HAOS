"""Public OFEN quarterly reference data, no BKW prices or user telemetry."""
import csv,io
from decimal import Decimal,InvalidOperation
from urllib.request import Request,urlopen

URL='https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv'
LIMIT=262144

def parse(data,year,quarter):
 if not isinstance(data,bytes) or len(data)>LIMIT:raise ValueError('Réponse OFEN invalide ou trop volumineuse')
 if type(year) is not int or not 2000<=year<=2100 or type(quarter) is not int or not 1<=quarter<=4:raise ValueError('Trimestre invalide')
 try:
  reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''))
  if not reader.fieldnames or not {'Year','Period','Price_pv_CHF_MWh'}.issubset(reader.fieldnames) or len(reader.fieldnames)!=len(set(reader.fieldnames)):raise ValueError('Colonnes OFEN invalides')
  matches=[r for r in reader if r.get('Year')==str(year) and r.get('Period')=='Q'+str(quarter)]
  if not matches:return None
  if len(matches)!=1:raise ValueError('Trimestre OFEN dupliqué')
  value=Decimal(matches[0]['Price_pv_CHF_MWh'])
  if not value.is_finite() or not Decimal('-10000')<=value<=Decimal('10000'):raise ValueError('Prix OFEN hors limites')
  return value/Decimal(1000)
 except (UnicodeError,InvalidOperation,KeyError,TypeError) as e:raise ValueError('Réponse OFEN invalide') from e

def fetch(year,quarter,opener=urlopen):
 request=Request(URL,headers={'Accept':'text/csv','User-Agent':'Surplus-PV/1.0'})
 with opener(request,timeout=8) as response:
  if response.geturl()!=URL:raise ValueError('Redirection OFEN refusée')
  payload=response.read(LIMIT+1)
 return parse(payload,year,quarter)
