import uuid
from typing import List, Dict, Any, Optional

def _mock_flights(origin: str, dest: str, depart: str, return_date: Optional[str], pax: int) -> List[Dict[str, Any]]:
    base=[{'carrier':'UA','number':'UA123','depart':'07:35','arrive':'10:58','duration':'5h23m','stops':0,'price':412},{'carrier':'AS','number':'AS345','depart':'09:15','arrive':'12:40','duration':'5h25m','stops':0,'price':398},{'carrier':'DL','number':'DL789','depart':'13:05','arrive':'18:05','duration':'6h00m','stops':1,'price':325}]
    out=[]
    for r in base:
        x=r.copy(); x.update({'id':str(uuid.uuid4())[:8],'origin':origin.upper(),'destination':dest.upper(),'depart_date':depart,'return_date':return_date,'pax':pax}); out.append(x)
    return out

def _mock_hotels(city: str, checkin: str, checkout: str, guests: int, max_price: Optional[int]) -> List[Dict[str, Any]]:
    base=[{'name':'Seabreeze Boutique','rating':4.6,'price':189,'address':'123 Ocean Ave','pet_friendly':True},{'name':'Mountain View Lodge','rating':4.4,'price':155,'address':'45 Ridge Rd','pet_friendly':True},{'name':'Downtown Comfort','rating':4.1,'price':129,'address':'9 Center St','pet_friendly':False}]
    out=[]
    for h in base:
        if max_price and h['price']>max_price: continue
        x=h.copy(); x.update({'id':str(uuid.uuid4())[:8],'city':city.title(),'checkin':checkin,'checkout':checkout,'guests':guests}); out.append(x)
    return out

def search_flights(origin: str, dest: str, depart: str, return_date: Optional[str], pax: int=1): return _mock_flights(origin,dest,depart,return_date,pax)

def search_hotels(city: str, checkin: str, checkout: str, guests: int=2, max_price: Optional[int]=None, pet_friendly: Optional[bool]=None):
    res=_mock_hotels(city,checkin,checkout,guests,max_price)
    if pet_friendly is not None: res=[r for r in res if r.get('pet_friendly')==pet_friendly]
    return res
