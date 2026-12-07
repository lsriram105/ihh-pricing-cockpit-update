import os, uuid
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import requests
from azure.identity import DefaultAzureCredential, ClientSecretCredential

class SharePointClient:
    def __init__(self,demo_mode=True,data_dir='data'):
        self.demo_mode=demo_mode
        self.data_dir=Path(data_dir)
        self.site_id=os.getenv('SHAREPOINT_SITE_ID','')
        self.pricing_list=os.getenv('PRICING_LIST_ID','')
        self.scenario_list=os.getenv('SCENARIO_LIST_ID','')
        self.audit_list=os.getenv('AUDIT_LIST_ID','')
        if not demo_mode:
            tenant=os.getenv('AZURE_TENANT_ID')
            client=os.getenv('AZURE_CLIENT_ID')
            secret=os.getenv('AZURE_CLIENT_SECRET')
            self.credential=ClientSecretCredential(tenant,client,secret) if secret else DefaultAzureCredential()

    def _token(self):
        return self.credential.get_token('https://graph.microsoft.com/.default').token

    def _headers(self):
        return {'Authorization':f'Bearer {self._token()}','Content-Type':'application/json'}

    def _read_list(self,list_id):
        url=f'https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{list_id}/items?expand=fields&$top=999'
        rows=[]
        while url:
            r=requests.get(url,headers=self._headers(),timeout=30); r.raise_for_status()
            payload=r.json(); rows.extend([x['fields']|{'_item_id':x['id'],'_etag':x.get('eTag')} for x in payload.get('value',[])])
            url=payload.get('@odata.nextLink')
        return pd.DataFrame(rows)

    def _create_item(self,list_id,fields):
        url=f'https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{list_id}/items'
        r=requests.post(url,headers=self._headers(),json={'fields':fields},timeout=30); r.raise_for_status()
        return r.json()['id']

    def update_item(self,list_id,item_id,fields,etag=None):
        url=f'https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{list_id}/items/{item_id}/fields'
        headers=self._headers()
        if etag: headers['If-Match']=etag
        r=requests.patch(url,headers=headers,json=fields,timeout=30); r.raise_for_status()
        return r.json()

    def read_pricing_records(self):
        if self.demo_mode:
            df=pd.read_csv(self.data_dir/'pricing_history.csv',parse_dates=['Month'])
        else:
            df=self._read_list(self.pricing_list); df['Month']=pd.to_datetime(df['Month'])
        return df

    def read_scenarios(self):
        return pd.read_csv(self.data_dir/'pricing_scenarios.csv') if self.demo_mode else self._read_list(self.scenario_list)

    def read_audit_log(self):
        return pd.read_csv(self.data_dir/'audit_log.csv') if self.demo_mode else self._read_list(self.audit_list)

    def create_scenario(self,fields):
        sid='SCN-'+uuid.uuid4().hex[:8].upper(); fields={'ScenarioID':sid,**fields}
        if self.demo_mode:
            path=self.data_dir/'pricing_scenarios.csv'; df=pd.read_csv(path); df=pd.concat([df,pd.DataFrame([fields])],ignore_index=True); df.to_csv(path,index=False)
            return sid
        self._create_item(self.scenario_list,fields); return sid

    def write_audit(self,fields):
        aid='AUD-'+uuid.uuid4().hex[:10].upper(); fields={'AuditID':aid,**fields}
        if self.demo_mode:
            path=self.data_dir/'audit_log.csv'; df=pd.read_csv(path); df=pd.concat([df,pd.DataFrame([fields])],ignore_index=True); df.to_csv(path,index=False)
            return aid
        self._create_item(self.audit_list,fields); return aid
