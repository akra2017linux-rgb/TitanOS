# TitanOS

Distribuição Linux experimental baseada no Arch Linux, com KDE Plasma e foco em facilidade de uso e jogos.

## Estado do projeto

Versão alvo: 0.3 experimental. A ISO ainda precisa ser compilada e validada. Não use em discos com dados importantes.

## Objetivos

- Live x86_64 com suporte BIOS Legacy e UEFI.
- Identidade visual própria, papéis de parede e GRUB personalizado.
- Instalador gráfico em português, com instalação em disco vazio e dual boot após validação.
- Seleção opcional de navegador, Steam, Heroic, Lutris e aplicativos de produtividade.
- Suporte a HD e SSD.

## Compilação experimental

Em um ambiente Arch Linux descartável, instale archiso e execute `sudo bash gerar.sh`. A ISO e o SHA-256 serão gravados em `out/`. A compilação não equivale a um teste de inicialização.

## Downloads

Consulte [GitHub Releases](https://github.com/akra2017linux-rgb/TitanOS/releases). Nenhuma ISO deve ser anunciada como estável sem testes de boot, instalação e preservação de dados.

## Testes

Comece em uma máquina virtual com disco vazio. Valide BIOS e UEFI separadamente. Não teste dual boot em um disco real sem backup.

### Teste automático de inicialização

Depois do build, duas VMs independentes iniciam a mesma ISO pelo leitor virtual,
com SeaBIOS e com OVMF sem Secure Boot. Cada uma verifica o SHA-256 de novo.
A ISO experimental continua disponível mesmo se o teste falhar. Confira os dois
resultados antes de usá-la.

A sonda do sistema live só é executada quando o produto SMBIOS é `TitanOS-CI`
e existe a porta serial. O primeiro sinal identifica o firmware observado no Linux.
Para o segundo, a sessão ativa do usuário configurado no SDDM (atualmente root)
deve ser Wayland ou X11 e o KWin e o plasmashell devem responder via D-Bus
duas vezes, com dez segundos de intervalo. A tela do SDDM não basta.

Os artefatos `TitanOS-QEMU-bios` e `TitanOS-QEMU-uefi` guardam logs e capturas
por sete dias. Consulte `teste.log`, `vm/serial.log`, `vm/qemu.log` e os PNGs
do QEMU. Se o Linux não alcançar a sonda, a serial pode ficar vazia.
Só há `plasma.png` após a confirmação. Confira visualmente essa captura.
Uma resposta do D-Bus não comprova que o desktop foi desenhado sem erros.

Para repetir em Ubuntu 24.04 com a ISO gerada pela versão que inclui a sonda,
use diretórios de saída novos e execute como usuário comum após instalar os pacotes.

```bash
sudo apt-get install qemu-system-x86 seabios ovmf python3
(cd out && sha256sum -c ./*.sha256)
python3 ci/qemu-boot.py bios out/titanos-*.iso teste-bios
python3 ci/qemu-boot.py uefi out/titanos-*.iso teste-uefi
```

Cada VM usa duas CPUs virtuais, 4 GiB de RAM, KVM se acessível ou TCG, sem
rede nem disco de instalação. O limite padrão é 900 segundos por modo.
Estes testes não cobrem a instalação, dual boot ou hardware físico.
