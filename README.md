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
