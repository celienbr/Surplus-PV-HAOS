import unittest
from decimal import Decimal
from haos_diagnostic.app.ofen_reference_140 import parse,fetch
class TestOFEN(unittest.TestCase):
 def test_parse_and_missing(self):
  data=b'Year,Period,Days,Price_pv_CHF_MWh\n2025,Q1,90,25.50\n'
  self.assertEqual(parse(data,2025,1),Decimal('.0255'));self.assertIsNone(parse(data,2025,2))
  with self.assertRaises(ValueError):parse(data+data.split(b'\n')[1]+b'\n',2025,1)
  with self.assertRaises(ValueError):parse(b'Year,Period,Price_pv_CHF_MWh\n2025,Q1,nan\n',2025,1)
 def test_http_double(self):
  class Response:
   def __enter__(self):return self
   def __exit__(self,*a):pass
   def geturl(self):return 'https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv'
   def read(self,n):return b'Year,Period,Price_pv_CHF_MWh\n2025,Q1,100\n'
  self.assertEqual(fetch(2025,1,lambda req,timeout:Response()),Decimal('.1'))
if __name__=='__main__':unittest.main()
