import json, sys, time, urllib.request
P=int(sys.argv[1]); N=int(sys.argv[2]); NP=int(sys.argv[3])
def rq(m, path, body=None):
    r=urllib.request.Request('http://localhost:%d%s'%(P,path), data=json.dumps(body).encode() if body else None, method=m, headers={'Authorization':'Bearer z','Content-Type':'application/fhir+json'})
    with urllib.request.urlopen(r) as x: return json.loads(x.read())
t=time.time(); pids=[]
for p in range(NP):
    ent=[{'fullUrl':'urn:uuid:pat','resource':{'resourceType':'Patient','name':[{'family':'P%d'%p}]},'request':{'method':'POST','url':'Patient'}}]
    for i in range(N):
        ent.append({'fullUrl':'urn:uuid:o%d'%i,'resource':{'resourceType':'Observation','status':'final','category':[{'coding':[{'system':'http://terminology.hl7.org/CodeSystem/observation-category','code':['laboratory','vital-signs'][i%2]}]}],
          'code':{'coding':[{'system':'http://loinc.org','code':'%d-%d'%(i%50,1)}]},'subject':{'reference':'urn:uuid:pat'},'effectiveDateTime':'2020-01-%02dT10:00:00Z'%(i%28+1),
          'valueQuantity':{'value':i,'unit':'mg','system':'http://unitsofmeasure.org','code':'mg'}},'request':{'method':'POST','url':'Observation'}})
    b=rq('POST','/',{'resourceType':'Bundle','type':'transaction','entry':ent})
    pids.append(b['entry'][0]['resource']['id'])
print('load %.1fs'%(time.time()-t))
for q in ['/Observation?patient=%s&category=laboratory'%pids[0], '/Observation?patient=%s&code=3-1'%pids[-1], '/Observation?code=3-1&_summary=count','/Observation?date=gt2020-01-15&_summary=count', '/Observation?patient=%s&category=laboratory&_revinclude=Provenance:target&_count=100'%pids[0]]:
    t=time.time(); b=rq('GET',q); print(q[:60], b['total'], '%.2fs'%(time.time()-t))
