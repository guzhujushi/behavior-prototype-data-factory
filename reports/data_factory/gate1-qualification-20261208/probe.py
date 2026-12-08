"""Self-authored finite contract and application checks, isolated from main repo.
No production data, frozen task, inherited test cases or network/credentials.
Expected values are computed without calling the candidate implementation.
"""
import copy
import datetime
import hashlib
import importlib
import itertools
import json
import sys

name = sys.argv[1]
f = getattr(importlib.import_module('candidate'),name)
checks = []
audit_events = []
def audit(event, args):
    if event == 'open' or event.startswith(('socket.','subprocess.','os.system','os.exec','os.spawn','os.remove','os.rename','os.mkdir')):
        audit_events.append(event)
sys.addaudithook(audit)


def check(args, expected=None, error=None, *, category='contract'):
    before = copy.deepcopy(args)
    event_start = len(audit_events)
    globals_before = {k:id(v) for k,v in f.__globals__.items()}
    try:
        value = f(*args)
        ok = error is None and type(value) is type(expected) and value == expected
        observed = {'type':type(value).__name__,'value':value}
    except Exception as exc:
        ok = error == type(exc).__name__
        observed = {'exception':type(exc).__name__}
    # Exact immutable argument domains only. A separate snapshot check catches
    # future mutable fixtures accidentally being added without an effect policy.
    unchanged = args == before
    globals_unchanged = globals_before == {k:id(v) for k,v in f.__globals__.items()}
    checks.append({'category':category,'case_sha256':hashlib.sha256(repr((args,expected,error)).encode()).hexdigest(),
        'status':'PASS' if ok and unchanged else 'FAIL','arguments_unchanged':unchanged,'global_bindings_unchanged':globals_unchanged,
        'audit_events':audit_events[event_start:],'observed':observed})


if name == 'bound':
    for low in range(-4,5):
        for high in range(low,6):
            for x in range(-12,13):
                check([x,low,high], sorted([x,low,high])[1])
    check([0,[],None],error='IndexError',category='outside-domain-observation')
    # Bounded actuator commands applied by a new telemetry consumer.
    for demand in [-500,-2,3,19,800]:
        check([demand,-100,100],max(-100,min(100,demand)),category='application:actuator')
elif name == 'wrap':
    for low in range(-3,4):
        for width in range(1,6):
            high=low+width
            for x in range(low-10*width,high+10*width+1):
                expected=x if low<=x<=high else (low+(x-low)%width if x<low else high-(high-x)%width)
                check([x,low,high],expected)
    # Invalid zero/negative widths are excluded, never run and never called PASS.
    for bearing,expected in [(-450,270),(450,90),(360,360),(0,0)]:
        check([bearing,0,360],expected,category='application:bearing-display')
elif name == 'is_insecure_scheme':
    schemes=['http','https','file','ftp','','HTTP','custom']
    for a,b in itertools.product(schemes,repeat=2):
        check([a,b],(a,b) in {(a,'file') for a in schemes if a!='file'}|{('https','http')})
    for target,expected in [('https',False),('http',True),('file',True),('ftp',False)]:
        check(['https',target],expected,category='application:redirect-warning-not-security-policy')
elif name == 'diff_day':
    origin=datetime.date(1999,12,20)
    dates=[origin+datetime.timedelta(days=i) for i in range(0,120,3)]
    for a,b in itertools.product(dates,repeat=2):
        check([a.isoformat(),b.isoformat()],b.toordinal()-a.toordinal())
    for a in ['2023-02-29','not-a-date','2024-13-01']:
        check([a,'2024-01-01'],error='ValueError',category='outside-domain-observation')
    for start,end,days in [('2024-02-28','2024-03-03',4),('2025-12-30','2026-01-03',4)]:
        check([start,end],days,category='application:billing-window')
elif name == 'get_q_date':
    for year in [1,99,1900,2000,2024,9999,-1,10000]:
        for quarter in range(1,5):
            # Year formatting is intentionally unrestricted by the original function.
            month=quarter*3
            day=30 if month in [6,9] else 31
            check([year,quarter],str(year)+'-'+str(month).zfill(2)+'-'+str(day))
    for quarter in [0,5,-1]:
        check([2024,quarter],error='KeyError',category='outside-domain-observation')
    for quarter,end in [(1,'2026-03-31'),(2,'2026-06-30'),(3,'2026-09-30'),(4,'2026-12-31')]:
        check([2026,quarter],end,category='application:reporting-calendar')
elif name in {'strip_syntax','normalize_from_import_string'}:
    for module in ['os','xml.etree','customer_import','pkg._cimport']:
        for members in ['value','first, second','_import, _cimport']:
            if name=='strip_syntax':
                check(['from '+module+' import ('+members+')'],module+' '+members.replace(',',''))
            else:
                check(['from  '+module+' import '+members],'from '+module+' import '+members)
    if name=='strip_syntax':
        check(['from p import from'], 'p from')  # remove one keyword occurrence only
        check(['[[i]]'], '_import')  # sentinel collision is documented, not silently ignored
        check(['from ledger import (amount, tax)'],'ledger amount tax',category='application:import-search-index')
    else:
        check([''], ' ')
        check(['from  ledger import amount, tax'],'from ledger import amount, tax',category='application:import-format-preview')
else:
    hosts=['alpha.example','beta.example:8080','www.gamma.example']
    if name=='absolute_url':
        for host,path in itertools.product(hosts,['clip','assets/video.m3u8','../manifest.mpd']):
            expected='https://'+host+('/manifest.mpd' if path.startswith('../') else '/stream/'+path)
            check(['https://'+host+'/stream/index',path],expected)
        check(['https://a.example/x','http://b.example/y'],'http://b.example/y')
        check(['https://a.example/x','https://[bad'],'',error='ValueError',category='outside-domain-observation')
        check(['https://cdn.example/video/index.m3u8','seg001.ts'],'https://cdn.example/video/seg001.ts',category='application:media-manifest')
    elif name=='prepend_www':
        for host in hosts:
            for scheme in ['http','https']:
                url=scheme+'://'+host+'/offers?q=2#top'
                expected=scheme+'://'+('' if host.startswith('www.') else 'www.')+host+'/offers?q=2#top'
                check([url],expected)
        check(['https://[bad'],'',error='ValueError',category='outside-domain-observation')
        check(['https://catalog.example/items'],'https://www.catalog.example/items',category='application:display-link')
    elif name=='update_scheme':
        for scheme in ['http','https','ftp']:
            for target in ['http://target.example/x','//target.example/x','target.example/x','target.example:8080/x']:
                for force in [False,True]:
                    expected=target if target.startswith('http:') and not force else scheme+'://'+target.removeprefix('http://').removeprefix('//')
                    check([scheme+'://origin.example',target,force],expected)
        check(['https://origin.example','https://[bad',True],'',error='ValueError',category='outside-domain-observation')
        check(['https://portal.example','//asset.example/style.css',False],'https://asset.example/style.css',category='application:asset-link')
    elif name=='url_equal':
        first='https://host.example/a;p?q=1#old'
        variations=['http://host.example/a;p?q=1#old','https://other.example/a;p?q=1#old','https://host.example/b;p?q=1#old','https://host.example/a;r?q=1#old','https://host.example/a;p?q=2#old','https://host.example/a;p?q=1#new']
        for index,second in enumerate(variations):
            for bits in itertools.product([False,True],repeat=6):
                check([first,second,*bits],bits[index])
        check([first,'https://[bad'],'',error='ValueError',category='outside-domain-observation')
        check(['https://docs.example/page#one','https://docs.example/page#two',False,False,False,False,False,True],True,category='application:bookmark-grouping')
    elif name=='url_concat':
        for host,base,part in itertools.product(hosts,['/api','/api/'],['v2','/v2/','v2/items']):
            check(['https://'+host+base,part],'https://'+host+'/api/'+part.strip('/'))
        check(['https://[bad','x'],'',error='ValueError',category='outside-domain-observation')
        check(['https://service.example/api','v3/orders'],'https://service.example/api/v3/orders',category='application:service-route')
    else:
        raise ValueError('unknown reviewed symbol')

result={'status':'PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL',
        'environment':{'implementation':sys.implementation.name,'python':sys.version.split()[0]},
        'scope':'finite explicit grids and self-authored consumer scenarios; not complete semantics',
        'checks':checks,'passed':sum(c['status']=='PASS' for c in checks),'failed':sum(c['status']!='PASS' for c in checks)}
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(result['status']!='PASS')
