#!/usr/bin/env python3
"""Run only inside a NEW disposable AL2023 container. No credentials needed."""
import datetime, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tarfile, time, urllib.request
P=pathlib.Path
ROOT=P('/lab'); E=ROOT/'evidence'/datetime.datetime.now(datetime.timezone.utc).strftime('run-%Y%m%dT%H%M%SZ'); E.mkdir(parents=True,exist_ok=True)
OLD='2023.12.20261120'; NEW='2023.12.20261204'
ADVISORIES=['ALAS2023-2026-'+n for n in ('3578','3566','3560','3514')]
PACKAGES=['nodejs22','nodejs22-libs','nodejs24','nodejs24-libs','openssl','openssl-libs','tomcat10','tomcat10-lib']
PROCS={}; LOGS=[]

def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(name,value): (E/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def cmd(name,args,ok=(0,)):
    t=time.monotonic(); start=utc(); print(name,flush=True)
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=900)
    (E/(name+'.log')).write_text('$ '+json.dumps(args)+'\n'+p.stdout)
    r=dict(name=name,command=args,started_utc=start,ended_utc=utc(),elapsed_seconds=round(time.monotonic()-t,3),exit_code=p.returncode)
    LOGS.append(r); save('commands',LOGS)
    if p.returncode not in ok: raise RuntimeError(str(r)+'\n'+p.stdout[-2500:])
    return p.stdout

def download(name,url):
    dest=ROOT/'downloads'/name; dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        data=dest.read_bytes()
        save('download-'+name,dict(url=url,source='previous-attempt-local-cache',checked_utc=utc(),
             bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),sha512=hashlib.sha512(data).hexdigest()))
        return dest
    t=utc()
    with urllib.request.urlopen(url,timeout=90) as r:
        data=r.read(); meta=dict(url=url,final_url=r.url,status=r.status,headers=dict(r.headers),fetched_utc=t,
                                bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),sha512=hashlib.sha512(data).hexdigest())
    dest.write_bytes(data); save('download-'+name,meta)
    return dest

def extract(path):
    # Archives are official and checksum verified. Still reject paths escaping the destination.
    dest=ROOT/'manual'; dest.mkdir(exist_ok=True)
    with tarfile.open(path) as tf:
        for m in tf.getmembers():
            if m.name.startswith('/') or '..' in P(m.name).parts: raise RuntimeError('Unsafe archive path')
            if m.issym() or m.islnk():
                target=(dest/P(m.name).parent/m.linkname) if m.issym() else (dest/m.linkname)
                if not target.resolve().is_relative_to(dest.resolve()): raise RuntimeError('Unsafe archive link')
        tf.extractall(dest)

def rpm():
    out=cmd('rpm-'+str(len(LOGS)),['rpm','-q','--qf','%{NAME} %{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n']+PACKAGES)
    return dict(line.split(' ',1) for line in out.splitlines())

def fileinfo(path):
    p=P(path)
    if not p.exists(): return dict(path=str(p),missing=True)
    st=p.stat()
    return dict(path=str(p),realpath=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                inode=st.st_ino,device=st.st_dev,size=st.st_size)

NODE=ROOT/'manual/node-v24.22.1-linux-x64/bin/node'
MANUAL_TC=ROOT/'manual/apache-tomcat-10.1.61'
FILES=['/usr/bin/node-22','/usr/bin/node-24','/usr/lib64/libnode.so.127','/usr/lib64/libnode.so.137',
       '/usr/lib64/libcrypto.so.3','/usr/lib64/libssl.so.3','/usr/share/java/tomcat10/catalina.jar',
       str(NODE),str(MANUAL_TC/'lib/catalina.jar')]

def tomcat_config(kind,home,port):
    base=ROOT/('tomcat-'+kind)
    for d in ('conf','webapps/ROOT','logs','temp','work'): (base/d).mkdir(parents=True,exist_ok=True)
    (base/'conf/server.xml').write_text('''<Server port="-1"><Service name="Catalina"><Connector address="127.0.0.1" port="%d" protocol="HTTP/1.1"/><Engine name="Catalina" defaultHost="localhost"><Host name="localhost" appBase="webapps" unpackWARs="false" autoDeploy="false"/></Engine></Service></Server>'''%port)
    (base/'conf/catalina.properties').write_text('common.loader=${catalina.home}/lib/*.jar\nserver.loader=\nshared.loader=\n')
    shutil.copyfile(home/'conf/web.xml',base/'conf/web.xml')
    jsp='''<%@ page contentType="application/json" import="org.apache.catalina.util.ServerInfo" %>{"pid":<%=ProcessHandle.current().pid()%>,"server":"<%=ServerInfo.getServerInfo()%>","java":"<%=System.getProperty("java.version")%>"}'''
    (base/'webapps/ROOT/version.jsp').write_text(jsp)
    return ['/usr/bin/java','-Xms32m','-Xmx128m','-Dcatalina.home='+str(home),'-Dcatalina.base='+str(base),
            '-Djava.io.tmpdir='+str(base/'temp'),'-cp',str(home/'bin/bootstrap.jar')+':'+str(home/'bin/tomcat-juli.jar'),
            'org.apache.catalina.startup.Bootstrap','start']

PORTS={'node22-rpm':19081,'node24-rpm':19082,'node24-manual':19083,'openssl':19084,'tomcat-rpm':19085,'tomcat-manual':19086}
def start_all(generation):
    commands={
      'node22-rpm':['/usr/bin/node-22','/tmp/node-probe.cjs','19081'],
      'node24-rpm':['/usr/bin/node-24','/tmp/node-probe.cjs','19082'],
      'node24-manual':[str(NODE),'/tmp/node-probe.cjs','19083'],
      'openssl':['/usr/bin/python3','/tmp/openssl-probe.py','19084'],
      'tomcat-rpm':tomcat_config('rpm',P('/usr/share/tomcat10'),19085),
      'tomcat-manual':tomcat_config('manual',MANUAL_TC,19086)}
    for name,args in commands.items():
        f=(E/(generation+'-'+name+'.log')).open('w')
        p=subprocess.Popen(args,stdout=f,stderr=subprocess.STDOUT); PROCS[name]=p
    for name in commands:
        for attempt in range(120):
            if PROCS[name].poll() is not None: raise RuntimeError(name+' exited; inspect process log')
            try:
                response(name); break
            except Exception: time.sleep(.25)
        else: raise RuntimeError(name+' not ready')

def response(name):
    path='/version.jsp' if name.startswith('tomcat') else '/'
    with urllib.request.urlopen('http://127.0.0.1:'+str(PORTS[name])+path,timeout=3) as r:
        return json.loads(r.read())

def snapshot(name):
    result=dict(timestamp_utc=utc(),rpm=rpm(),files={f:fileinfo(f) for f in FILES},processes={},
      boot_id=P('/proc/sys/kernel/random/boot_id').read_text().strip(),
      release=cmd(name+'-release',['rpm','-q','system-release']),
      override=P('/etc/dnf/vars/releasever').read_text() if P('/etc/dnf/vars/releasever').exists() else None)
    for key,proc in PROCS.items():
        pid=proc.pid; path=P('/proc')/str(pid)
        maps=(path/'maps').read_text(); (E/(name+'-'+key+'-maps.txt')).write_text(maps)
        result['processes'][key]=dict(pid=pid,start_ticks=(path/'stat').read_text().rsplit(') ',1)[1].split()[19],
            response=response(key),exe_link=os.readlink(path/'exe'),executable=fileinfo(path/'exe'),
            relevant_maps=[line for line in maps.splitlines() if any(x in line for x in ('libcrypto','libssl','libnode','catalina.jar','/bin/node'))],
            commandline=(path/'cmdline').read_bytes().replace(b'\0',b' ').decode())
    save(name,result); return result

def stop_all():
    for p in PROCS.values():
        if p.poll() is None: p.terminate()
    for p in PROCS.values():
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait()
    PROCS.clear()

def main():
    assert P('/etc/os-release').read_text().find('ID="amzn"')>=0
    assert OLD in cmd('initial-release',['rpm','-q','system-release'])
    assert not (E/'before.json').exists(),'Use a fresh container for each complete run'
    cmd('os',['cat','/etc/os-release'])
    cmd('repo-before',['dnf','repolist','-v'])
    cmd('packages-before',['rpm','-qa','--qf','%{NAME} %{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n'])
    baseline={'nodejs22':'1:22.23.5-1.amzn2023.0.1.x86_64','nodejs24':'1:24.22.3-1.amzn2023.0.1.x86_64',
              'openssl':'1:3.5.8-1.amzn2023.0.4.x86_64','tomcat10':'1:10.1.61-1.amzn2023.0.1.noarch'}
    installed=rpm()
    assert all(installed[k]==v for k,v in baseline.items()),'A fresh baseline is required'
    cmd('rpm-signature-key',['rpm','-qi','gpg-pubkey'])
    nodefile=download('node-v24.22.1-linux-x64.tar.xz','https://nodejs.org/dist/v24.22.1/node-v24.22.1-linux-x64.tar.xz')
    sums=download('node-SHASUMS256.txt','https://nodejs.org/dist/v24.22.1/SHASUMS256.txt')
    expected=next(l.split()[0] for l in sums.read_text().splitlines() if l.endswith(nodefile.name))
    assert hashlib.sha256(nodefile.read_bytes()).hexdigest()==expected
    (E/'node-SHASUMS256.txt').write_bytes(sums.read_bytes()); extract(nodefile)
    tcfile=download('apache-tomcat-10.1.61.tar.gz','https://archive.apache.org/dist/tomcat/tomcat-10/v10.1.61/bin/apache-tomcat-10.1.61.tar.gz')
    tcsha=download('tomcat-SHA512.txt','https://archive.apache.org/dist/tomcat/tomcat-10/v10.1.61/bin/apache-tomcat-10.1.61.tar.gz.sha512')
    expected=re.search(r'\b[0-9a-fA-F]{128}\b',tcsha.read_text()).group().lower()
    assert hashlib.sha512(tcfile.read_bytes()).hexdigest()==expected
    (E/'tomcat-SHA512.txt').write_bytes(tcsha.read_bytes()); extract(tcfile)
    cmd('manual-rpm-ownership',['rpm','-qf',str(NODE),str(MANUAL_TC/'lib/catalina.jar')],ok=(0,2))
    cmd('ldd-rpm-node24',['ldd','/usr/bin/node-24'])
    cmd('ldd-manual-node24',['ldd',str(NODE)])
    cmd('smart-restart-installed',['rpm','-q','smart-restart'],ok=(0,1))
    start_all('original')
    before=snapshot('before')
    cmd('check-update-pinned',['dnf','check-update']+['nodejs22','nodejs24','openssl','tomcat10'],ok=(0,100))
    cmd('check-update-target',['dnf','check-update','--releasever='+NEW]+['nodejs22','nodejs24','openssl','tomcat10'],ok=(0,100))
    for advisory in ADVISORIES:
        cmd('pinned-'+advisory,['dnf','updateinfo','info','--advisory='+advisory])
        cmd('target-'+advisory,['dnf','updateinfo','info','--releasever='+NEW,'--advisory='+advisory])
    flags=['--advisory='+a for a in ADVISORIES]
    cmd('advisory-dry-run',['dnf','upgrade-minimal','--assumeno','--releasever='+NEW]+flags,ok=(0,1))
    cmd('apply-advisories',['dnf','upgrade-minimal','-y','--releasever='+NEW]+flags)
    applied=snapshot('after-update-before-restart')
    cmd('remaining-advisories',['dnf','updateinfo','list','--available','--releasever='+NEW]+flags)
    cmd('new-node22',['/usr/bin/node-22','-p','JSON.stringify({node:process.version,openssl:process.versions.openssl})'])
    cmd('new-node24',['/usr/bin/node-24','-p','JSON.stringify({node:process.version,openssl:process.versions.openssl})'])
    cmd('new-openssl',['openssl','version','-a'])
    cmd('new-tomcat',['java','-cp','/usr/share/java/tomcat10/catalina.jar','org.apache.catalina.util.ServerInfo'])
    stop_all();start_all('restarted'); restarted=snapshot('after-restart')
    expected={'nodejs22':'1:22.23.5-1.amzn2023.0.2.x86_64','nodejs24':'1:24.23.0-1.amzn2023.0.1.x86_64',
      'openssl':'1:3.5.8-1.amzn2023.0.5.x86_64','tomcat10':'1:10.1.62-1.amzn2023.0.1.noarch'}
    checks={}
    for pkg,v in expected.items():
        checks['rpm-'+pkg]=applied['rpm'][pkg]==v and before['rpm'][pkg]!=v
    for key in PROCS:
        b=before['processes'][key]; a=applied['processes'][key]; r=restarted['processes'][key]
        checks['same-process-during-update-'+key]=(b['pid'],b['start_ticks'])==(a['pid'],a['start_ticks'])
        checks['new-process-after-restart-'+key]=(a['pid'],a['start_ticks'])!=(r['pid'],r['start_ticks'])
        if 'manual' in key:
            checks['manual-version-unchanged-'+key]=b['response'].get('node',b['response'].get('server'))==r['response'].get('node',r['response'].get('server'))
    for f in (str(NODE),str(MANUAL_TC/'lib/catalina.jar')):
        checks['manual-sha-unchanged-'+f]=before['files'][f]['sha256']==restarted['files'][f]['sha256']
    checks['rpm-tomcat-old-class-retained']=before['processes']['tomcat-rpm']['response']['server']==applied['processes']['tomcat-rpm']['response']['server']
    checks['rpm-tomcat-new-after-restart']=restarted['processes']['tomcat-rpm']['response']['server']=='Apache Tomcat/10.1.62'
    checks['rpm-node24-old-version-retained']=applied['processes']['node24-rpm']['response']['node']==before['processes']['node24-rpm']['response']['node']
    checks['rpm-node24-new-after-restart']=restarted['processes']['node24-rpm']['response']['node']=='v24.23.0'
    checks['libcrypto-file-changed']=before['files']['/usr/lib64/libcrypto.so.3']['sha256']!=applied['files']['/usr/lib64/libcrypto.so.3']['sha256']
    checks['old-libcrypto-still-mapped']=any('(deleted)' in x and 'libcrypto' in x for x in applied['processes']['openssl']['relevant_maps'])
    checks['new-libcrypto-mapped-after-restart']=not any('(deleted)' in x for x in restarted['processes']['openssl']['relevant_maps'])
    save('checks',checks)
    assert all(checks.values()),checks
    cmd('full-release-upgrade',['dnf','upgrade','-y','--releasever='+NEW])
    cmd('release-after-full-upgrade',['rpm','-q','system-release'])
    cmd('repo-after-full-upgrade',['dnf','repolist','-v'])
    cmd('check-update-after-full-upgrade',['dnf','check-update']+['nodejs22','nodejs24','openssl','tomcat10'],ok=(0,100))
    cmd('packages-final',['rpm','-qa','--qf','%{NAME} %{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n'])
    save('completed',dict(timestamp_utc=utc(),checks_passed=len(checks),all_checks_passed=all(checks.values()),old_release=OLD,target_release=NEW))
    print(json.dumps(checks,indent=2),flush=True)

try: main()
except Exception as exc:
    save('failure',dict(timestamp_utc=utc(),error=repr(exc)))
    raise
finally: stop_all()
