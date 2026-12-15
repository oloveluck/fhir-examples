import json, sys, threading, urllib.request, urllib.error, http.client
P=int(sys.argv[1]); errs=[]; cnt=[0]
def worker(k):
    for i in range(60):
        try:
            if i%3==0:
                body=json.dumps({'resourceType':'Bundle','type':'transaction','entry':[{'fullUrl':'urn:uuid:a','resource':{'resourceType':'Patient','name':[{'family':'S%d'%k}]},'request':{'method':'POST','url':'Patient'}},
                    {'resource':{'resourceType':'Observation','status':'final','code':{'text':'t'},'subject':{'reference':'urn:uuid:a'}},'request':{'method':'POST','url':'Observation'}}]}).encode()
                r=urllib.request.Request('http://localhost:%d/'%P,data=body,method='POST',headers={'Authorization':'Bearer x','Content-Type':'application/fhir+json'})
            else:
                r=urllib.request.Request('http://localhost:%d/Observation?patient.name=S%d&_count=5'%(P,k),headers={'Authorization':'Bearer x'})
            with urllib.request.urlopen(r) as x: x.read(); cnt[0]+=1
        except Exception as e: errs.append(repr(e))
    # keep-alive with http.client
    c=http.client.HTTPConnection('localhost',P)
    for i in range(30):
        c.request('GET','/Patient?family=S%d'%k,headers={'Authorization':'Bearer x'}); r=c.getresponse(); r.read()
        if r.status!=200: errs.append(r.status)
        cnt[0]+=1
ts=[threading.Thread(target=worker,args=(k,)) for k in range(12)]
[t.start() for t in ts]; [t.join() for t in ts]
print('ok requests', cnt[0], 'errors', len(errs), errs[:3])
