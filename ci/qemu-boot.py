#!/usr/bin/env python3
"""Testa uma ISO live e guarda os diagnósticos em um diretório novo."""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time


def command(conn, stream, name, **args):
    payload = {"execute": name, "arguments": args}
    conn.sendall(json.dumps(payload).encode() + b"\n")
    while True:
        reply = json.loads(stream.readline())
        if "error" in reply:
            raise RuntimeError(reply["error"])
        if "return" in reply:
            return reply["return"]  # Ignora eventos assíncronos do QMP.


def serial_lines(path):
    # OVMF pode posicionar o cursor sem pular linha antes do primeiro sinal.
    data = path.read_text(errors="replace").replace("\x1b[2J", "\n")
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", data).splitlines()


def watch(vm, conn, stream, opts):
    out, mode = opts.output, opts.mode
    started = time.monotonic()

    def capture(name):
        path = out / (name + ".png")
        command(conn, stream, "screendump", filename=str(path.resolve()), format="png")
        if not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError(f"Captura inválida: {path}")

    if "QMP" not in json.loads(stream.readline()):
        raise RuntimeError("QMP não respondeu")
    command(conn, stream, "qmp_capabilities")
    boot = False
    next_shot = 2
    while True:
        elapsed = int(time.monotonic() - started)
        if vm.poll() is not None:
            raise RuntimeError(f"QEMU encerrou antes da confirmação (código {vm.returncode})")
        lines = serial_lines(out / "serial.log")
        if not boot and f"TITANOS_BOOT {mode}" in lines:
            boot = True
            print(f"{elapsed}s | Linux iniciou em {mode}", flush=True)
            capture("linux")
        if boot and f"TITANOS_PLASMA {mode}" in lines:
            capture("plasma-ready")
            print(f"{elapsed}s | Plasma e KWin responderam em {mode}", flush=True)
            # O D-Bus já pode responder durante a animação de entrada.
            for delay in range(5, 46, 5):
                time.sleep(5)
                if vm.poll() is not None:
                    raise RuntimeError("QEMU encerrou durante a captura")
                capture(f"plasma-{delay:02d}s")
            capture("plasma")
            capture("apos-plasma")
            # Esta VM não possui disco de instalação. F8 na janela de boas-vindas
            # abre apenas a primeira tela do assistente. Esc exibe o desktop.
            if opts.inspect_ui:
                key = "f8" if mode == "uefi" else "esc"
                command(conn, stream, "send-key", keys=[{"type": "qcode", "data": key}])
                time.sleep(20 if mode == "uefi" else 4)
                capture("assistente" if mode == "uefi" else "desktop")
            return
        if elapsed >= opts.timeout:
            capture("timeout")
            missing = "KDE Plasma" if boot else f"boot Linux em {mode}"
            raise TimeoutError(f"{elapsed}s sem confirmação de {missing}")
        if elapsed >= next_shot:
            capture(f"tela-{elapsed:04d}s")
            next_shot = elapsed + (2 if elapsed < 20 else 10)
        time.sleep(1)


def run(opts, temp):
    out = opts.output
    kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
    args = [
        "qemu-system-x86_64", "-machine", "q35",
        "-accel", "kvm" if kvm else "tcg", "-cpu", "host" if kvm else "max",
        "-smp", "2", "-m", "4096", "-vga", "virtio", "-display", "none",
        "-nic", "none", "-no-reboot", "-boot", "order=d",
        "-smbios", "type=1,product=TitanOS-CI",
        "-cdrom", str(opts.iso.resolve(strict=True)),
        "-serial", f"file:{out}/serial.log", "-monitor", "none", "-qmp", "stdio",
    ]
    if opts.mode == "uefi":
        code = opts.ovmf / "OVMF_CODE_4M.fd"
        nvram = temp / "vars.fd"
        shutil.copyfile(opts.ovmf / "OVMF_VARS_4M.fd", nvram)
        args += ["-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
                 "-drive", f"if=pflash,format=raw,unit=1,file={nvram}"]
    print(subprocess.check_output([args[0], "--version"], text=True).splitlines()[0])
    print(json.dumps(args), flush=True)
    # Canal privado para QMP. Sem VNC, SSH ou portas TCP abertas.
    host, guest = socket.socketpair()
    with host, guest, (out / "qemu.log").open("wb") as log:
        host.settimeout(15)
        vm = subprocess.Popen(args, stdin=guest, stdout=guest, stderr=log)
        guest.close()
        try:
            with host.makefile("rb") as stream:
                watch(vm, host, stream, opts)
        finally:
            if vm.poll() is None:
                vm.terminate()
                try:
                    vm.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    vm.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("bios", "uefi"))
    parser.add_argument("iso", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ovmf", type=Path, default=Path("/usr/share/OVMF"))
    parser.add_argument("--inspect-ui", action="store_true")
    parser.add_argument("--timeout", type=int, default=900)
    options = parser.parse_args()
    options.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as directory:
        try:
            run(options, Path(directory))
        except (OSError, RuntimeError, ValueError) as error:
            raise SystemExit(f"FALHA ({options.mode}): {error}") from error
