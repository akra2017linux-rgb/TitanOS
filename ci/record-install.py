#!/usr/bin/env python3
"""Record genuine QEMU footage and attempt a GUI installation on a disposable disk.
No network, host mounts or host disks attached. Fail closed on an unrecognized screen.
"""
import argparse
import csv
import io
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from PIL import Image, ImageOps

def normalize(value):
    s=unicodedata.normalize("NFKD",value.lower())
    return " ".join("".join(x for x in s if not unicodedata.combining(x)).split())

class VM:
    def __init__(self,iso,disk,out,varsfile,segment):
        self.out=out;self.segment=segment;self.lock=threading.Lock()
        self.socketpath=out/(segment+".qmp")
        self.log=(out/(segment+"-qemu.log")).open("wb")
        kvm=os.access("/dev/kvm",os.R_OK|os.W_OK)
        args=["qemu-system-x86_64","-machine","q35","-accel","kvm" if kvm else "tcg",
              "-cpu","host" if kvm else "max","-smp","2","-m","4096","-vga","virtio",
              "-display","none","-nic","none","-no-reboot",
              "-device","qemu-xhci","-device","usb-tablet",
              "-drive",f"if=virtio,format=qcow2,file={disk}",
              "-drive","if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
              "-drive",f"if=pflash,format=raw,unit=1,file={varsfile}",
              "-boot","order=d" if iso else "order=c",
              "-serial",f"file:{out}/{segment}-serial.log","-monitor","none",
              "-qmp",f"unix:{self.socketpath},server=on,wait=off"]
        if iso:args += ["-smbios","type=1,product=TitanOS-CI","-cdrom",str(iso)]
        print("VM",segment,"QEMU private, disposable disk only",flush=True)
        self.proc=subprocess.Popen(args,stdout=self.log,stderr=self.log)
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(25)
        for _ in range(100):
            try:self.sock.connect(str(self.socketpath));break
            except OSError:
                if self.proc.poll() is not None:raise RuntimeError("QEMU exited before QMP")
                time.sleep(.2)
        else:raise RuntimeError("QMP did not become ready")
        self.stream=self.sock.makefile("rb")
        assert "QMP" in json.loads(self.stream.readline())
        self.qmp("qmp_capabilities")
        self.stop=threading.Event();self.error=None
        self.fflog=(out/(segment+"-ffmpeg.log")).open("wb")
        self.ff=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","warning","-y","-f","rawvideo","-pix_fmt","rgb24",
           "-video_size","960x540","-framerate","5","-i","pipe:0","-c:v","libx264","-preset","veryfast",
           "-crf","24","-pix_fmt","yuv420p","-movflags","+faststart",str(out/(segment+".mp4"))],
           stdin=subprocess.PIPE,stdout=self.fflog,stderr=self.fflog)
        self.thread=threading.Thread(target=self.record,daemon=True);self.thread.start()
    def qmp(self,name,**arguments):
        with self.lock:
            self.sock.sendall(json.dumps({"execute":name,"arguments":arguments}).encode()+b"\n")
            while True:
                reply=json.loads(self.stream.readline())
                if "error" in reply:raise RuntimeError(str(reply["error"]))
                if "return" in reply:return reply["return"]
    def capture(self,path):
        self.qmp("screendump",filename=str(path),format="png")
        return Image.open(path).convert("RGB")
    def record(self):
        path=self.out/(self.segment+"-record-frame.png")
        try:
            while not self.stop.is_set() and self.proc.poll() is None:
                start=time.monotonic()
                im=self.capture(path)
                im=ImageOps.contain(im,(960,540),Image.Resampling.LANCZOS)
                frame=Image.new("RGB",(960,540),"black");frame.paste(im,((960-im.width)//2,(540-im.height)//2))
                self.ff.stdin.write(frame.tobytes())
                self.stop.wait(max(0,.2-(time.monotonic()-start)))
        except Exception as e:
            if not self.stop.is_set():
                self.error=str(e);print("Recorder stopped",self.error,flush=True)
    def keys(self,*keys):
        self.qmp("send-key",keys=[{"type":"qcode","data":k} for k in keys],**{"hold-time":80})
        time.sleep(.12)
    def type(self,text):
        special={" ":"spc","/":"slash","-":"minus",".":"dot","_":"minus","=":"equal"}
        for ch in text:
            if ch.isupper():self.keys("shift",ch.lower())
            elif ch=="_":self.keys("shift","minus")
            else:self.keys(special.get(ch,ch))
    def keep_awake(self,phase):
        """Guest-only tablet movement; no clicks, keys, or changes to the ISO."""
        self.qmp("input-send-event",events=[
            {"type":"abs","data":{"axis":"x","value":10400+800*(phase%2)}},
            {"type":"abs","data":{"axis":"y","value":1700}}])
    def click(self,x,y,w,h):
        absx=max(0,min(32767,int(x*32767/max(1,w-1))))
        absy=max(0,min(32767,int(y*32767/max(1,h-1))))
        self.qmp("input-send-event",events=[
           {"type":"abs","data":{"axis":"x","value":absx}},
           {"type":"abs","data":{"axis":"y","value":absy}}])
        time.sleep(.15)
        self.qmp("input-send-event",events=[{"type":"btn","data":{"down":True,"button":"left"}}])
        time.sleep(.10)
        self.qmp("input-send-event",events=[{"type":"btn","data":{"down":False,"button":"left"}}])
        time.sleep(.35)
    def ocr(self,name):
        path=self.out/(name+".png")
        im=self.capture(path)
        def recognize(source,psm,offset_x=0,offset_y=0,scale=1):
            raw=subprocess.check_output(["tesseract",str(source),"stdout","-l","por+eng","--psm",str(psm),"tsv"],stderr=subprocess.DEVNULL,text=True)
            groups={}
            for d in csv.DictReader(io.StringIO(raw),delimiter="\t"):
                word=d.get("text","").strip()
                if not word or d.get("level")!="5":continue
                k=(d["block_num"],d["par_num"],d["line_num"])
                x,y,w,h=(int(d[v]) for v in ("left","top","width","height"))
                groups.setdefault(k,[]).append((word,offset_x+x/scale,offset_y+y/scale,w/scale,h/scale))
            lines=[];tokens=[]
            for words in groups.values():
                txt=" ".join(w[0] for w in words);x=min(w[1] for w in words);y=min(w[2] for w in words)
                r=max(w[1]+w[3] for w in words);b=max(w[2]+w[4] for w in words)
                lines.append((normalize(txt),x,y,r,b))
                tokens.extend((normalize(w),x,y,x+width,y+height) for w,x,y,width,height in words)
            return lines,tokens
        lines,tokens=recognize(path,11)
        text="\n".join(v[0] for v in lines)
        # The actual installer window on the 1280x800 VM is centered at
        # (127,85)-(1153,675). OCR the high-contrast enlarged window plus
        # the observed navigation strip, then map coordinates back.
        if any(v in text for v in ("instalador titanos","instatador titanos","instalador de titanos","titanos installer")):
            if (im.width,im.height)==(1280,800):
                for box,scale,psm in [((125,50,1156,710),2,11),((840,620,1154,678),3,6),((840,655,1154,707),3,6)] + ([((300,210,980,610),3,11)] if name.startswith("08") else []):
                    l,t,r,b=box
                    crop=ImageOps.autocontrast(ImageOps.grayscale(im.crop(box))).resize(((r-l)*scale,(b-t)*scale))
                    with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
                        crop.save(tmp.name);extra,extra_tokens=recognize(tmp.name,psm,l,t,scale)
                    lines=extra+lines;tokens=extra_tokens+tokens
                text="\n".join(v[0] for v in lines)
        if name.startswith(("11-login","12-konsole","13-sistema-instalado","15-tty")):
            box=(int(im.width*.06),int(im.height*.08),int(im.width*.94),int(im.height*.90))
            l,t,r,b=box;scale=2
            crop=ImageOps.autocontrast(ImageOps.grayscale(im.crop(box))).resize(((r-l)*scale,(b-t)*scale))
            with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
                crop.save(tmp.name);extra,extra_tokens=recognize(tmp.name,11,l,t,scale)
            lines=extra+lines;tokens=extra_tokens+tokens;text="\n".join(v[0] for v in lines)
        (self.out/(name+".txt")).write_text(text+"\n",encoding="utf-8")
        return (im.width,im.height,lines,text,tokens)
    def find(self,state,terms,bottom=False):
        matches=[v for v in state[2] if any(normalize(t) in v[0] for t in terms)]
        if not matches:return None
        return max(matches,key=lambda x:(x[2],x[1])) if bottom else matches[0]
    def wait(self,name,terms,seconds=40):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if self.proc.poll() is not None:raise RuntimeError("VM encerrada: "+name)
            state=self.ocr(name)
            if self.find(state,terms):
                print("SCREEN",name,state[3][:350].replace("\n"," | "),flush=True);return state
            time.sleep(2)
        raise RuntimeError("Tela nao identificada: "+name)
    def click_label(self,state,terms,bottom=False):
        v=self.find(state,terms,bottom)
        if not v:raise RuntimeError("Controle nao encontrado: "+",".join(terms))
        _,l,t,r,b=v;self.click((l+r)/2,(t+b)/2,state[0],state[1])
    def button(self,state,terms):
        # Match a real bottom navigation label, not a substring of debug logs.
        candidates=[v for v in state[4] if v[2]>state[1]*.75 and v[1]>state[0]*.67 and
            any(re.fullmatch(r"[ &<>|]*"+re.escape(normalize(t))+r"[ &<>|]*",v[0]) for t in terms)]
        return max(candidates,key=lambda v:(v[2],v[1])) if candidates else None
    def gui_next(self,name,seconds=100,content=()):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if self.proc.poll() is not None:raise RuntimeError("VM encerrada: "+name)
            state=self.ocr(name)
            button=self.button(state,["próximo","preximo","avançar","seguinte","next"])
            if (button and self.find(state,["instalador titanos","instatador titanos","instalador de titanos","titanos installer"]) and not self.find(state,["error: fatal","key not found"]) and
                (not content or any(normalize(v) in state[3] for v in content))):
                print("GUI",name,state[3][:450].replace("\n"," | "),flush=True);return state
            time.sleep(2)
        raise RuntimeError("Tela de navegação não confirmada: "+name)
    def press_button(self,state,terms):
        v=self.button(state,terms)
        if not v:raise RuntimeError("Botão não confirmado: "+",".join(terms))
        _,l,t,r,b=v;self.click((l+r)/2,(t+b)/2,state[0],state[1])
    def next(self,state):
        self.press_button(state,["próximo","preximo","avançar","seguinte","next"]);time.sleep(4)
    def fill(self,state,terms,value):
        v=self.find(state,terms)
        if not v:raise RuntimeError("Campo não encontrado: "+",".join(terms))
        _,l,t,r,b=v
        # Calamares 3.4 page_usersetup.ui places inputs immediately BELOW labels.
        x=l+65
        self.click(x,b+17,state[0],state[1]);self.keys("ctrl","a");self.type(value)
        time.sleep(1)
    def close(self):
        self.stop.set()
        self.thread.join(timeout=25)
        try:self.ff.stdin.close()
        except Exception:pass
        try:self.ff.wait(timeout=45)
        except subprocess.TimeoutExpired:self.ff.kill();self.ff.wait()
        if self.proc.poll() is None:
            try:self.qmp("quit")
            except Exception:pass
            try:self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
        self.stream.close();self.sock.close();self.log.close();self.fflog.close()

def install(vm):
    serial=vm.out/(vm.segment+"-serial.log")
    until=time.monotonic()+600
    while time.monotonic()<until:
        if serial.exists() and "TITANOS_PLASMA uefi" in serial.read_text(errors="replace"):break
        # The original recording shows Plasma even without the serial marker.
        # Require the actual welcome panel, rather than a guessed boot timeout.
        observed=vm.ocr("01-boot-check")
        if vm.find(observed,["que bom ter voce aqui","escolha uma paisagem"]) and vm.find(observed,["instalar titanos"]):
            print("Live desktop confirmed visually by its welcome controls",flush=True);break
        if vm.proc.poll() is not None:raise RuntimeError("Falha de boot Live")
        time.sleep(3)
    else:raise RuntimeError("KDE Plasma não iniciou")
    time.sleep(28)
    state=vm.wait("01-boas-vindas",["instalar titanos"],50)
    vm.click_label(state,["instalar titanos"]);time.sleep(15)
    # Only accept an actual navigation button. If it fails, capture startup
    # diagnostics from a terminal without treating log text as GUI controls.
    try:
        state=vm.gui_next("02-instalador",120)
    except RuntimeError:
        vm.keys("alt","f2");time.sleep(3);vm.ocr("02a-executar")
        vm.type("konsole");vm.keys("ret");time.sleep(12)
        vm.ocr("02b-terminal")
        vm.type("calamares -d");vm.keys("ret");time.sleep(20)
        try:state=vm.gui_next("02c-calamares-direto",100)
        except RuntimeError:
            vm.ocr("02d-diagnostico-calamares")
            raise RuntimeError("Calamares não apresentou interface; ver 02d")
    vm.next(state)
    state=vm.gui_next("03-localizacao",70,["regiao:","zona:","region:","zone:","mapa","map"]);vm.next(state)
    state=vm.gui_next("04-teclado",70,["modelo do teclado","modelo de teclad","keyboard model","layout","brazilian abnt2"]);vm.next(state)
    state=vm.wait("05-disco",["apagar disco","apagar o disco","erase disk","erase the disk"],90)
    vm.click_label(state,["apagar disco","apagar o disco","erase disk","erase the disk"]);time.sleep(4)
    vm.next(vm.ocr("05-disco-selecionado"))
    state=vm.wait("06-usuario",["qual e o seu nome","qual o seu nome","what is your name","escolha uma senha"],90)
    vm.fill(state,["qual é o seu nome","qual o seu nome","what is your name"],"Teste TitanOS")
    state=vm.ocr("06-nome-preenchido")
    vm.fill(state,["qual nome voce quer usar","what name do you want","nome de usuário"],"tester")
    state=vm.ocr("06-login-preenchido")
    vm.fill(state,["qual e o nome deste computador","what is the name of this computer"],"titanos-test")
    state=vm.ocr("06-host-preenchido")
    vm.fill(state,["escolha uma senha","choose a password"],"Titanos2027Demo")
    vm.keys("tab");vm.type("Titanos2027Demo")
    time.sleep(3)
    state=vm.ocr("06-usuario-preenchido")
    if "tester" not in state[3] or "titanos-test" not in state[3]:
        raise RuntimeError("Campos de conta não confirmados visualmente")
    vm.next(state)
    state=vm.wait("07-resumo",["resumo","summary","apagar disco","erase disk"],75)
    # Only the qcow2 created in main() is writable; require the summary button.
    if "/dev/vda" not in state[3] or "40,00 gib" not in state[3]:
        raise RuntimeError("Resumo não confirmou o disco virtual de 40 GiB")
    vm.press_button(state,["instalar","install"]);time.sleep(5)
    state=vm.wait("08-confirmacao",["instalar agora","install now"],70)
    # The dialog's control must be recognized as two adjacent words rather
    # than accidentally clicking the surrounding summary text.
    pairs=[]
    for a in state[4]:
        for b in state[4]:
            if (a[0],b[0]) in (("instalar","agora"),("install","now")) and abs(a[2]-b[2])<14 and 0<=b[1]-a[3]<35:
                pairs.append((a,b))
    if not pairs:raise RuntimeError("Botão de confirmação não reconhecido; ver 08")
    a,b=max(pairs,key=lambda pair:pair[0][2])
    vm.click((a[1]+b[3])/2,(a[2]+a[4])/2,state[0],state[1])
    time.sleep(5)
    # Keep the live guest active during long filesystem copies. The tablet
    # moves in blank desktop space without clicking or changing settings.
    end=time.monotonic()+2700
    next_evidence=0
    phase=0
    while time.monotonic()<end:
        if vm.proc.poll() is not None:raise RuntimeError("VM encerrou durante a instalação")
        vm.keep_awake(phase);phase+=1
        state=vm.ocr("09-progresso")
        now=time.monotonic()
        if now>=next_evidence:
            elapsed=int(2700-(end-now))
            for ext in ("png","txt"):
                shutil.copyfile(vm.out/f"09-progresso.{ext}",vm.out/f"09-progresso-{elapsed:04}s.{ext}")
            print("PROGRESS",elapsed,"s",state[3][:350].replace("\n"," | "),flush=True)
            next_evidence=now+60
        if vm.find(state,["installation failed","falha na instalação","falha de instalação","instalação falhou","erro na instalação"]):
            raise RuntimeError("Calamares informou falha; ver captura 09-progresso")
        if vm.find(state,["tudo pronto","tudo concluído","all done","instalação concluída","installation complete","instalação terminada","concluída com sucesso","successfully installed"]) and vm.find(state,["foi instalado","has been installed","instalação concluída","installation complete","successfully installed"]):
            vm.capture(vm.out/"10-instalacao-concluida.png")
            print("INSTALAÇÃO: conclusão visual; reinício sem ISO ainda precisa confirmar",flush=True);return
        time.sleep(12)
    raise RuntimeError("Calamares não confirmou conclusão no limite")

def wait_panel(vm, name, seconds=270):
    """Require the desktop clock in the actual bottom taskbar."""
    end=time.monotonic()+seconds
    phase=0
    while time.monotonic()<end:
        vm.keep_awake(phase);phase+=1
        state=vm.ocr(name)
        with Image.open(vm.out/(name+".png")) as full:
            box=(int(full.width*.90625),int(full.height*.9375),int(full.width*.96875),full.height)
            crop=ImageOps.autocontrast(ImageOps.grayscale(full.crop(box))).resize((320,200))
            with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
                crop.save(tmp.name)
                clock=subprocess.check_output(["tesseract",tmp.name,"stdout","-l","por+eng","--psm","6"],stderr=subprocess.DEVNULL,text=True)
        if re.search(r"\b\d{1,2}:\d{2}\b",clock) and re.search(r"\d{2}/\d{2}/\d{4}",clock):
            return state
        time.sleep(12)
    raise RuntimeError("Painel do Plasma não confirmado pela leitura da barra inferior")

def independent_desktop_checks(vm):
    # The 1280×800 panel from two actual installed-session recordings has
    # Dolphin pinned at (172,779). Only click after the real panel is visible.
    panel=wait_panel(vm,"12-painel-pronto")
    vm.capture(vm.out/"12-painel-pronto.png")
    if (panel[0],panel[1])==(1280,800):
        vm.click(172,779,1280,800);time.sleep(8)
        try:
            vm.wait("12-dolphin-direto",["locais","places","documentos","downloads"],90)
            print("Dolphin aberto diretamente pelo painel; conferir captura",flush=True)
            vm.keys("alt","f4");time.sleep(5)
        except RuntimeError:
            print("Dolphin via painel não confirmado; verificar captura",flush=True)
    # Verify the native lock before any KRunner-dependent steps.
    vm.keys("meta_l","l");time.sleep(15);vm.keep_awake(0);time.sleep(5)
    state=vm.wait("12-bloqueio-instalado",["desbloquear","unlock","senha","password"],60)
    vm.capture(vm.out/"12-bloqueio-instalado.png")
    if not vm.find(state,["teste titanos","tester"]):
        raise RuntimeError("Tela de bloqueio não confirmou a conta instalada")
    vm.type("Titanos2027Demo");vm.keys("ret")
    wait_panel(vm,"12-desbloqueado",110)
    print("Bloqueio e retorno ao painel da sessão instalada confirmados por captura",flush=True)

def first_use(vm):
    state=vm.wait("11-login",["senha","password","iniciar sessão","log in","login","teste titanos"],720)
    if not vm.find(state,["teste titanos","test titanos"]):
        raise RuntimeError("Login da conta de teste ainda não confirmado")
    # Actual SDDM screenshot shows the password field beneath Teste TitanOS.
    if (state[0],state[1])==(1280,800):
        vm.click(767,489,state[0],state[1])
    vm.type("Titanos2027Demo");vm.keys("ret")
    # Prior run reached the branded wallpaper only after >90s. Wait for a
    # responding graphical terminal, not merely a wallpaper or arbitrary delay.
    time.sleep(75)
    try:
        independent_desktop_checks(vm)
    except RuntimeError as e:
        print("Verificação independente:",e,flush=True)
    terminal=None
    for phase in range(6):
        vm.keep_awake(phase)
        vm.capture(vm.out/f"12-desktop-espera-{phase}.png")
        vm.keys("alt","f2");time.sleep(6)
        vm.type("konsole");vm.keys("ret")
        try:
            candidate=vm.wait(f"12-konsole-{phase}",["tester@","tester at","tester titanos-test","testerqtitanos-test","testerotitanos-test"],55)
            if "tester" in candidate[3] and "titanos-test" in candidate[3]:
                terminal=candidate;break
        except RuntimeError:
            pass
    if terminal is None:
        # Distinguish an unavailable graphical session from a failed OS boot.
        # Collect evidence from the installed guest's textual login, no edits.
        vm.keys("ctrl","alt","f3");time.sleep(12)
        try:
            vm.wait("15-tty-login",["login:"],45)
            vm.type("tester");vm.keys("ret");time.sleep(4)
            vm.type("Titanos2027Demo");vm.keys("ret");time.sleep(8)
            for n,cmd in enumerate(("hostnamectl status","findmnt -n -o SOURCE -T .","whoami","systemctl --user --failed --no-pager","systemctl --user status plasma-krunner.service --no-pager","systemctl --user status plasma-ksplash.service --no-pager","journalctl --user -b -n 30 --no-pager")):
                vm.type(cmd);vm.keys("ret");time.sleep(7);vm.ocr(f"15-tty-diagnostico-{n}")
        except RuntimeError as e:
            print("TTY diagnosis incomplete",e,flush=True)
        raise RuntimeError("Primeira sessão gráfica não confirmou Konsole; ver diagnóstico TTY e capturas")
    vm.capture(vm.out/"12-primeiro-desktop.png")
    for cmd in ("hostnamectl status","findmnt -n -o SOURCE -T .","findmnt -n -o TARGET -T .","whoami"):
        vm.type(cmd);vm.keys("ret");time.sleep(4)
    state=vm.ocr("13-sistema-instalado")
    if not ("titanos" in state[3] and ("/dev/vda" in state[3] or "/dev/vda2" in state[3]) and "tester" in state[3]):
        raise RuntimeError("Não confirmou TitanOS instalado em disco na tela")
    # Launch Dolphin from confirmed Konsole; wait for its actual window.
    vm.type("dolphin");vm.keys("ret")
    state=vm.wait("14-dolphin",["locais","places","documentos","downloads"],120)
    if not vm.find(state,["locais","places","documentos","downloads"]):
        raise RuntimeError("Dolphin não confirmado visualmente")
    vm.capture(vm.out/"14-dolphin-confirmado.png")
    vm.keys("alt","f4");time.sleep(4)
    vm.keys("alt","f4");time.sleep(4)
    vm.capture(vm.out/"16-desktop-final.png")
    print("PASS: KDE e terminal em boot de disco sem ISO; Dolphin aberto",flush=True)
    # Native KDE greeter: no replacement authentication code, no disabled lock.
    vm.keys("meta_l","l");time.sleep(15);vm.keep_awake(1);time.sleep(5)
    vm.ocr("17-bloqueio-instalado")

def main():
    parser=argparse.ArgumentParser();parser.add_argument("iso",type=Path);parser.add_argument("out",type=Path);args=parser.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        disk=Path(d)/"empty-install-test.qcow2";nvram=Path(d)/"vars.fd"
        subprocess.run(["qemu-img","create","-f","qcow2",str(disk),"40G"],check=True)
        shutil.copyfile("/usr/share/OVMF/OVMF_VARS_4M.fd",nvram)
        vm=VM(args.iso.resolve(),disk,out,nvram,"01-live-instalacao")
        try:
            install(vm)
            # Capture the actual Plasma lockscreen only after completion, so
            # the deliberately locked Live root is never needed again.
            try:
                vm.keys("meta_l","l");time.sleep(15)
                vm.keep_awake(0);time.sleep(5)
                vm.ocr("10a-bloqueio-live")
            except Exception as e:
                print("Captura opcional de bloqueio Live:",e,flush=True)
        finally:vm.close()
        vm=VM(None,disk,out,nvram,"02-primeiro-uso")
        try:first_use(vm)
        finally:vm.close()
    (out/"result.txt").write_text("PASS: instalacao UEFI no disco virtual, boot sem ISO e primeira utilização.\n")
if __name__=="__main__":main()

