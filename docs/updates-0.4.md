# TitanOS 0.4 — primeira etapa experimental das atualizações

Este branch implementa pacotes e um teste real de repositório local assinado por chave efêmera, servindo por HTTP dentro de um container descartável. **Não é um repositório público de produção, nem uma ISO 0.4 testada.** Não confiar a chave efêmera do CI em máquinas pessoais.

## O que está incluído
- Pacotes de branding, wallpapers, versão, aplicativo Qt e configuração de repositório desativada. Os pacotes são construídos com makepkg, usando recursos existentes da 0.3 e checksums de payload.
- Interface de atualização em português: usa checkupdates com banco temporário e só abre Konsole com sudo pacman -Syu após confirmação em uma instalação não Live. Não baixa/instala seleções isoladas nem usa --noconfirm fora do CI. O modo --demo é fictício e nunca abre Pacman.
- CI constrói duas revisões dos pacotes, publica-as em repositório HTTP local com banco e pacotes assinados, instala a primeira revisão, consulta atualizações, atualiza a segunda, confere versão e preserva arquivo de usuário. Testa assinatura adulterada e interface Qt em modo demo.

## Próximos marcos (não habilitados automaticamente)
1. Validar instalação e reinício em VM com discos descartáveis BIOS/UEFI. Testar dual boot separadamente e preservar dados.
2. Integrar os pacotes à próxima ISO e migrar somente arquivos já existentes e não gerenciados, com verificação de propriedade e backups seletivos. Não usar --overwrite '*'. Separar Live, configurações editáveis e recursos instalados. Não alterar os arquivos pertencentes a pacotes Arch sem migração explícita.
3. Configurar hospedagem HTTPS e chave de assinatura permanente sob controle do responsável pelo projeto. Chave privada permanece protegida e nunca no GitHub público nem na ISO; pacotes+DB assinados, chave pública verificável e canal testing primeiro. Publicar arquivos de pacote antes de promover banco; manter pacote referenciado e recuperar versões de forma testada.
4. Validar uma atualização real após instalação em VM, a preservação de configurações, perda de rede, falta de espaço, conflito, interrupção e boot após reinício. Propor promoção stable só depois de resultados e aprovação. Novas ISOs são para instalação limpa e recuperação.
5. Sincronização de preferências e arquivos pessoais na nuvem fica para fase posterior, opcional e com conta/consentimento próprios.

Continuar com Arch Linux upstream e atualizar o sistema inteiro. Não replicar a totalidade dos repositórios Arch.
