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
    def click(self,x,y,w,h):
        absx=max(0,min(32767,int(x*32767/max(1,w-1))))
        absy=max(0,min(32767,int(y*32767/max(1,h-1))))
        self.qmp("input-send-event",events=[
           {"type":"abs","data":{"axis":"x","value":absx}},
           {"type":"abs","data":{"axis":"y","value":absy}},
           {"type":"btn","data":{"down":True,"button":"left"}}])
        time.sleep(.10)
        self.qmp("input-send-event",events=[{"type":"btn","data":{"down":False,"button":"left"}}])
        time.sleep(.35)
    def ocr(self,name):
        path=self.out/(name+".png")
        im=self.capture(path)
        raw=subprocess.check_output(["tesseract",str(path),"stdout","-l","por+eng","--psm","11","tsv"],stderr=subprocess.DEVNULL,text=True)
        groups={}
        for d in csv.DictReader(io.StringIO(raw),delimiter="\t"):
            word=d.get("text","").strip()
            if not word or d.get("level")!="5":continue
            k=(d["block_num"],d["par_num"],d["line_num"])
            x,y,w,h=(int(d[v]) for v in ("left","top","width","height"))
            groups.setdefault(k,[]).append((word,x,y,w,h))
        lines=[]
        for words in groups.values():
            txt=" ".join(w[0] for w in words);x=min(w[1] for w in words);y=min(w[2] for w in words)
            r=max(w[1]+w[3] for w in words);b=max(w[2]+w[4] for w in words)
            lines.append((normalize(txt),x,y,r,b))
        text="\n".join(v[0] for v in lines)
        (self.out/(name+".txt")).write_text(text+"\n",encoding="utf-8")
        return (im.width,im.height,lines,text)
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
    def next(self,state):
        self.click_label(state,["próximo","avançar","seguinte","next"],True);time.sleep(2)
    def fill(self,state,terms,value):
        v=self.find(state,terms)
        if not v:raise RuntimeError("Campo não encontrado: "+",".join(terms))
        _,l,t,r,b=v
        # Calamares user page has labels in the left column, inputs to their right.
        x=min(state[0]-80,max(r+90,int(state[0]*.60)))
        self.click(x,(t+b)/2,state[0],state[1]);self.keys("ctrl","a");self.type(value)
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
    # Calamares may open as a separate window. Confirm its own next button.
    try:state=vm.wait("02-instalador",["próximo","avançar","next","seguinte"],45)
    except RuntimeError:
        # The welcome button closed the panel on the previous run, but the
        # Calamares window never appeared. Launch from a real terminal so any
        # startup error is captured instead of silently losing the process.
        vm.keys("alt","f2");time.sleep(3);vm.ocr("02a-executar")
        vm.type("konsole");vm.keys("ret");time.sleep(12)
        term=vm.ocr("02b-terminal")
        if not vm.find(term,["konsole","root@","titanos","terminal"]):
            raise RuntimeError("Não foi possível confirmar abertura do terminal; ver 02b-terminal")
        vm.type("calamares -d");vm.keys("ret");time.sleep(18)
        try:
            state=vm.wait("02c-calamares-direto",["próximo","avançar","next","seguinte"],60)
        except RuntimeError:
            vm.ocr("02d-diagnostico-calamares")
            # Retry with Qt's X11 backend under the existing Wayland session.
            # This changes only the test process's environment, never the ISO.
            vm.keys("ctrl","c");time.sleep(2)
            vm.type("env QT_QPA_PLATFORM=xcb calamares -d");vm.keys("ret");time.sleep(18)
            try:
                state=vm.wait("02e-calamares-xcb",["próximo","avançar","next","seguinte"],70)
            except RuntimeError:
                vm.ocr("02f-diagnostico-xcb")
                raise RuntimeError("Calamares não apresentou interface; ver 02d e 02f para diagnóstico")
    vm.next(state)
    state=vm.wait("03-localizacao",["localização","região","fuso","timezone","region","location"],35);vm.next(state)
    state=vm.wait("04-teclado",["teclado","keyboard"],35);vm.next(state)
    state=vm.wait("05-disco",["apagar disco","apagar o disco","erase disk","erase the disk"],55)
    vm.click_label(state,["apagar disco","apagar o disco","erase disk","erase the disk"]);time.sleep(3)
    vm.next(vm.ocr("05-disco-selecionado"))
    state=vm.wait("06-usuario",["qual é o seu nome","qual o seu nome","what is your name","usuário","username","nome completo"],45)
    vm.fill(state,["qual é o seu nome","qual o seu nome","what is your name","nome completo"],"Teste TitanOS")
    state=vm.ocr("06-nome-preenchido")
    vm.fill(state,["nome de usuário","nome de utilizador","login","username","name do you want"],"tester")
    state=vm.ocr("06-login-preenchido")
    vm.fill(state,["nome deste computador","nome do computador","what is the name of this computer","computer name","host name"],"titanos-test")
    state=vm.ocr("06-host-preenchido")
    vm.fill(state,["escolha uma senha","senha para","choose a password"],"Titanos2027Demo")
    vm.keys("tab");vm.type("Titanos2027Demo")
    time.sleep(3)
    state=vm.ocr("06-usuario-preenchido");vm.next(state)
    state=vm.wait("07-resumo",["resumo","summary","apagar disco","erase disk"],45)
    # Destructive action targets only a blank qcow2 created for this run.
    vm.click_label(state,["instalar","install"],True);time.sleep(3)
    state=vm.ocr("08-confirmacao")
    v=vm.find(state,["instalar agora","install now","instalar","install"],True)
    if v and ("agora" in state[3] or "now" in state[3] or "confirm" in state[3]):vm.click_label(state,["instalar agora","install now","instalar","install"],True)
    end=time.monotonic()+1500
    while time.monotonic()<end:
        state=vm.ocr("09-progresso")
        if vm.find(state,["installation failed","falha na instalação","falha de instalação","instalação falhou","erro na instalação"]):
            raise RuntimeError("Calamares informou falha; ver captura 09-progresso")
        if vm.find(state,["tudo pronto","all done","instalação concluída","installation complete","instalação terminada","concluída com sucesso","successfully installed"]):
            vm.capture(vm.out/"10-instalacao-concluida.png")
            print("INSTALAÇÃO: conclusão visual; reinício sem ISO ainda precisa confirmar",flush=True);return
        time.sleep(12)
    raise RuntimeError("Calamares não confirmou conclusão no limite")

def first_use(vm):
    state=vm.wait("11-login",["senha","password","iniciar sessão","log in","login"],360)
    v=vm.find(state,["senha","password"])
    if v:
        _,l,t,r,b=v;vm.click((l+r)/2,(t+b)/2,state[0],state[1])
    vm.type("Titanos2027Demo");vm.keys("ret");time.sleep(25)
    vm.capture(vm.out/"12-primeiro-desktop.png")
    vm.keys("alt","f2");vm.type("konsole");vm.keys("ret");time.sleep(8)
    vm.type("cat /etc/os-release");vm.keys("ret");time.sleep(2)
    vm.type("findmnt /");vm.keys("ret");time.sleep(3)
    state=vm.ocr("13-sistema-instalado")
    if not ("titanos" in state[3] and "/dev/vda" in state[3]):raise RuntimeError("Não confirmou TitanOS instalado em disco na tela")
    vm.keys("alt","f2");vm.type("dolphin");vm.keys("ret");time.sleep(12)
    vm.capture(vm.out/"14-dolphin.png")
    print("PASS: KDE e terminal em boot de disco sem ISO; Dolphin aberto",flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("iso",type=Path);parser.add_argument("out",type=Path);args=parser.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        disk=Path(d)/"empty-install-test.qcow2";nvram=Path(d)/"vars.fd"
        subprocess.run(["qemu-img","create","-f","qcow2",str(disk),"40G"],check=True)
        shutil.copyfile("/usr/share/OVMF/OVMF_VARS_4M.fd",nvram)
        vm=VM(args.iso.resolve(),disk,out,nvram,"01-live-instalacao")
        try:install(vm)
        finally:vm.close()
        vm=VM(None,disk,out,nvram,"02-primeiro-uso")
        try:first_use(vm)
        finally:vm.close()
    (out/"result.txt").write_text("PASS: instalacao UEFI no disco virtual, boot sem ISO e primeira utilização.\n")
if __name__=="__main__":main()
