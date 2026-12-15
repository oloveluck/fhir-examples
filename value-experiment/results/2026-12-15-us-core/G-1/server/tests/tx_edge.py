import json, sys, urllib.request, urllib.error
P=int(sys.argv[1]); B='http://localhost:%d'%P
def rq(m, path, body=None, h=None):
    hh={'Authorization':'Bearer z','Content-Type':'application/fhir+json'}; hh.update(h or {})
    r=urllib.request.Request(B+path, data=json.dumps(body).encode() if body is not None else None, method=m, headers=hh)
    try:
        with urllib.request.urlopen(r) as x: d=x.read(); return x.status, json.loads(d) if d else None
    except urllib.error.HTTPError as e: d=e.read(); return e.code, json.loads(d) if d else None
org={'resourceType':'Organization','identifier':[{'system':'https://github.com/synthetichealth/synthea','value':'org-1'}],'name':'Synthea Hospital'}
pr={'resourceType':'Practitioner','identifier':[{'system':'http://hl7.org/fhir/sid/us-npi','value':'999'}],'name':[{'family':'Doc'}]}
tx={'resourceType':'Bundle','type':'transaction','entry':[
 {'fullUrl':'urn:uuid:p1','resource':{'resourceType':'Patient','name':[{'family':'Synth','given':['Ann']}],'gender':'female','birthDate':'1980-01-02',
   'generalPractitioner':[{'reference':'Practitioner?identifier=http://hl7.org/fhir/sid/us-npi|999'}],
   'managingOrganization':{'reference':'Organization?identifier=https://github.com/synthetichealth/synthea|org-1'}},'request':{'method':'POST','url':'Patient'}},
 {'fullUrl':'urn:uuid:e1','resource':{'resourceType':'Encounter','status':'finished','class':{'system':'http://terminology.hl7.org/CodeSystem/v3-ActCode','code':'AMB'},
   'subject':{'reference':'urn:uuid:p1'},'period':{'start':'2020-01-01T10:00:00-05:00','end':'2020-01-01T11:00:00-05:00'},
   'serviceProvider':{'reference':'Organization?identifier=https://github.com/synthetichealth/synthea|org-1'}},'request':{'method':'POST','url':'Encounter'}},
 {'fullUrl':'urn:uuid:o1','resource':{'resourceType':'Organization', **{k:v for k,v in org.items() if k!='resourceType'}},'request':{'method':'POST','url':'Organization','ifNoneExist':'identifier=https://github.com/synthetichealth/synthea|org-1'}},
 {'fullUrl':'urn:uuid:pr1','resource':pr,'request':{'method':'POST','url':'Practitioner','ifNoneExist':'identifier=http://hl7.org/fhir/sid/us-npi|999'}},
 {'fullUrl':'urn:uuid:ob1','resource':{'resourceType':'Observation','status':'final','category':[{'coding':[{'system':'http://terminology.hl7.org/CodeSystem/observation-category','code':'vital-signs'}]}],
   'code':{'coding':[{'system':'http://loinc.org','code':'8867-4'}]},'subject':{'reference':'urn:uuid:p1'},'encounter':{'reference':'urn:uuid:e1'},
   'effectiveDateTime':'2020-01-01T10:30:00-05:00','valueQuantity':{'value':72,'unit':'/min','system':'http://unitsofmeasure.org','code':'/min'}},'request':{'method':'POST','url':'Observation'}},
]}
st,b=rq('POST','/',tx); print(st,[e['response']['status'] for e in b['entry']])
pat=b['entry'][0]['resource']; print('patient refs', pat['generalPractitioner'], pat['managingOrganization'])
obs=b['entry'][4]['resource']; print('obs refs', obs['subject'], obs['encounter'])
# again: ifNoneExist should now match existing org/practitioner
st,b=rq('POST','/',tx); print('second', st,[e['response']['status'] for e in b['entry']])
st,b=rq('GET','/Organization?identifier=org-1'); print('orgs', b['total'])
pid=pat['id']
st,b=rq('GET','/Observation?patient=%s&code=8867-4&value-quantity=gt70'%pid); print('vq', b['total'])
st,b=rq('GET','/Observation?patient=%s&date=2020-01-01T10:30:00-05:00'%pid.replace('+','%2B')); print('date eq', b['total'])
st,b=rq('GET','/Observation?patient=%s&date=2020-01-01T15:30:00%%2B00:00'%pid); print('date eq utc', b['total'])
st,b=rq('GET','/Encounter?patient=%s&date=ge2020-01-01T10:30:00-05:00'%pid); print('enc ge', b['total'])
st,b=rq('GET','/Encounter?patient=%s&date=2020-01-01'%pid); print('enc day', b['total'])
st,b=rq('GET','/Patient?name=Synth&birthdate=1980-01-02'); print('pat', b['total'])
st,b=rq('GET','/Patient/%s/Observation?category=vital-signs'%pid); print('compartment', b['total'])
st,b=rq('GET','/Patient?_has:Observation:patient:code=8867-4'); print('_has', b['total'])
st,b=rq('GET','/Observation?patient.name=Synth'); print('chain', b['total'])
st,b=rq('GET','/Observation?subject:Patient.birthdate=1980-01-02'); print('chain typed', b['total'])
# rollback: transaction with a bad entry
bad={'resourceType':'Bundle','type':'transaction','entry':[
 {'fullUrl':'urn:uuid:x1','resource':{'resourceType':'Patient','name':[{'family':'Rollback'}]},'request':{'method':'POST','url':'Patient'}},
 {'fullUrl':'urn:uuid:x2','resource':{'resourceType':'Observation','status':'final','code':{'text':'x'},'subject':{'reference':'Practitioner?identifier=nomatch'}},'request':{'method':'POST','url':'Observation'}}]}
st,b=rq('POST','/',bad); print('bad tx', st, b['issue'][0]['diagnostics'])
st,b=rq('GET','/Patient?family=Rollback'); print('rolled back ->', b['total'])
bad['type']='batch'
st,b=rq('POST','/',bad); print('batch', st, [e['response']['status'] for e in b['entry']])
bad2={'resourceType':'Bundle','type':'batch','entry':[{'resource':{'resourceType':'Patient'},'request':{'method':'PUT','url':'Patient/bad id!'}},
  {'request':{'method':'GET','url':'Patient?family=Rollback'}},{'request':{'method':'DELETE','url':'Patient/nonexist'}}]}
st,b=rq('POST','/',bad2); print('batch2', st, [e['response']['status'] for e in b['entry']], b['entry'][1].get('resource',{}).get('total'))
# absolute fullUrl with POST and relative refs
ab={'resourceType':'Bundle','type':'transaction','entry':[
 {'fullUrl':'http://other.org/fhir/Patient/abc','resource':{'resourceType':'Patient','id':'abc','name':[{'family':'Abso'}]},'request':{'method':'POST','url':'Patient'}},
 {'fullUrl':'http://other.org/fhir/Condition/c1','resource':{'resourceType':'Condition','id':'c1','subject':{'reference':'Patient/abc'},'code':{'text':'x'},
   'category':[{'coding':[{'system':'http://terminology.hl7.org/CodeSystem/condition-category','code':'problem-list-item'}]}]},'request':{'method':'POST','url':'Condition'}}]}
st,b=rq('POST','/',ab); print('abs', st, b['entry'][0]['resource']['id'], b['entry'][1]['resource']['subject'])
st,b=rq('PATCH','/Patient/'+pid,[{'op':'replace','path':'/gender','value':'male'}],{'Content-Type':'application/json-patch+json'}); print('patch', st, b.get('gender'), b['meta']['versionId'])
st,b=rq('GET','/Patient?_sort=-birthdate&_count=2'); print('sort', st, [e['resource'].get('birthDate') for e in b['entry']])
st,b=rq('GET','/Condition?patient=%s&category=problem-list-item'%b['entry'][0]['resource']['id']); print('cond', st)
st,b=rq('GET','/_history?_count=3'); print('syshist', st, b['total'])
