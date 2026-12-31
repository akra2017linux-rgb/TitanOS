# TitanOS

Distribuição Linux experimental baseada no Arch Linux, com KDE Plasma e foco em facilidade de uso e jogos.

## Estado do projeto

A versão 0.3 experimental traz o Plasma em português do Brasil, o teclado ABNT2, o horário de Brasília e quatro papéis de parede. A tela de boas-vindas permite trocar o fundo, explorar o sistema e abrir o instalador gráfico Calamares.

A sessão live usa a conta root com login automático. Use-a para testes em uma VM descartável. O instalador exige confirmação e não pré-seleciona uma ação de particionamento. A opção de instalar ao lado de outro sistema depende da estrutura do disco. A instalação, o redimensionamento de partições e a preservação de dados ainda não foram validados. Mantenha um backup e não use esta versão em discos com dados importantes.

## Objetivos

- Live x86_64 com suporte BIOS Legacy e UEFI.
- Identidade visual própria, papéis de parede e GRUB personalizado.
- Instalador gráfico em português, com instalação em disco vazio e dual boot após validação.
- Seleção opcional de navegador, Steam, Heroic, Lutris e aplicativos de produtividade.
- Suporte a HD e SSD.

## Compilação experimental

Em um ambiente Arch Linux descartável, instale as dependências e execute a compilação.

```bash
sudo pacman -Syu --needed - < titanos/instalador/dependencias.txt
sudo bash gerar.sh
```

O Calamares 3.4.3 é compilado a partir do arquivo de fontes publicado pelo Debian, com verificação SHA-256. A ISO e o SHA-256 serão gravados em `out/`. A compilação não equivale a um teste de inicialização.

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
A imagem `plasma.png` registra a confirmação. A VM permanece ativa por mais
45 segundos para a captura `apos-plasma.png`. Confira as duas visualmente.
Com `--inspect-ui`, o teste em BIOS envia Esc para registrar o desktop e o
teste em UEFI envia F8 para registrar o assistente. Não há disco de destino.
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
