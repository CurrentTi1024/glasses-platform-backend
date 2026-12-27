import json,yaml
from pathlib import Path
from jsonschema import Draft202012Validator,FormatChecker
p=Path(__file__).resolve().parent
s=yaml.safe_load((p/'openapi.yaml').read_text())
m=json.loads((p/'mock.json').read_text())
assert s['openapi']=='3.1.0'
def validate(schema,data):
 root={**schema,'components':s['components']}
 Draft202012Validator.check_schema(root)
 Draft202012Validator(root,format_checker=FormatChecker()).validate(data)
ops={v['post']['operationId']:(k,v['post']) for k,v in s['paths'].items()}
assert len(ops)==7 and set(ops)==set(m['operations'])
def check(op,data,request=True):
 path,o=ops[op]
 if request:
  schema=next(iter(o['requestBody']['content'].values()))['schema']
  validate(schema,data['request'])
 schema=o['responses'][str(data['httpStatus'])]['content']['application/json']['schema']
 validate(schema,data['response'])
for op,d in m['operations'].items():
 assert d['method']=='POST' and d['path']==ops[op][0]
 check(op,d)
for op,examples in m['errors'].items():
 for ex in examples:check(op,ex,False)
for group in ['flow','negativeScenarios','policyScenarios']:
 for d in m[group]:check(d['operation'],d)
for op,(_,o) in ops.items():
 for status,r in o['responses'].items():
  content=r['content']['application/json']
  for k,ex in content['examples'].items():validate(content['schema'],ex['value'])
# explicit negative schema tests, not runtime business policy.
bad=[('create', dict(m['operations']['create']['request'],status='PUBLISHED')),
 ('create',dict(m['operations']['create']['request'],iconUrl='https://apps.example.com/x.png')),
 ('update',dict(m['operations']['update']['request'],iconUrl='https://apps.example.com/x.png')),
 ('uploadIcon',{'appId':'knowledge','expectedRevision':1}),
 ('create',dict(m['operations']['create']['request'],appId='Knowledge')),
 ('create',dict(m['operations']['create']['request'],entryUrl='http://apps.example.com/knowledge')),
 ('create',dict(m['operations']['create']['request'],requiredCapabilities=['display','display'])),
 ('create',dict(m['operations']['create']['request'],appName='   ')),
 ('update',dict(m['operations']['update']['request'],status='DRAFT')),
 ('list',{'pageSize':101}),('list',{'page':0}),
 ('setStatus',{'appId':'knowledge','status':'DISABLED','expectedRevision':1}),
 ('setStatus',{'appId':'knowledge','status':'DRAFT','expectedRevision':0})]
from jsonschema.exceptions import ValidationError
for op,data in bad:
 try:validate(next(iter(ops[op][1]['requestBody']['content'].values()))['schema'],data)
 except ValidationError:continue
 raise AssertionError((op,data))
from openapi_spec_validator import validate_spec
validate_spec(s)
# Application DTO intentionally supports additive fields; strict requests reject new fields.
app=m['operations']['detail']['response']['data']
validate({'$ref':'#/components/schemas/App'},dict(app,serverAddedField=True))
# Check the sequential data transition of the supplied fixture, not a real server.
assert [(d['response']['data']['status'],d['response']['data']['revision']) for d in m['flow'] if d['operation'] in ('create','uploadIcon','setStatus','update')]==[('DRAFT',1),('DRAFT',2),('PUBLISHED',3),('PUBLISHED',4),('DRAFT',5)]
print('PASS: OpenAPI 3.1,',len(ops),'operations,',sum(len(v) for v in m['errors'].values()),'error examples,',len(m['flow']),'flow steps,',len(m['negativeScenarios'])+len(m['policyScenarios']),'edge scenarios,',len(bad),'invalid requests rejected; all OpenAPI examples, additive DTO and mock state transitions.')
