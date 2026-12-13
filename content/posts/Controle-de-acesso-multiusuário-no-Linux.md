---
title: Controle de acesso e segurança multiusuário no Linux
date: 2026-11-19
description: Compartilhar uma máquina Linux não significa compartilhar seus arquivos, credenciais e privilégios. Um guia prático de isolamento e controle de acesso no Arch Linux e NixOS.
tags: Linux, Segurança, Arch Linux, NixOS, Hardening
authorship: ai-assisted
categories: Artigos
---

![Capa do Post](assets/capas/Cyberpunk-Linux-Security-Isolation.png)

# Controle de acesso e segurança multiusuário no Linux

Existe uma diferença importante entre permitir que alguém use seu computador e permitir que essa pessoa tenha acesso ao seu ambiente.

No Linux, essa separação não depende de esconder ícones, criar uma senha para abrir determinado programa ou torcer para que outro usuário não encontre seus arquivos. Ela depende de mecanismos reais de controle de acesso: usuários, grupos, permissões, políticas de autorização, isolamento de processos e privilégios administrativos.

Isso importa especialmente em máquinas compartilhadas. Um notebook usado por mais de uma pessoa, uma estação de desenvolvimento ou até um computador utilizado para testes pode concentrar chaves SSH, tokens de acesso, senhas, credenciais de rede e arquivos de trabalho.

A pergunta não deveria ser apenas quem consegue entrar no sistema, mas o que cada conta consegue fazer depois de entrar.

Neste guia, vamos trabalhar com Arch Linux e NixOS, explorando como reduzir a exposição entre usuários sem transformar a administração da máquina em um exercício de sofrimento.

## 1. O modelo de segurança começa nos usuários

O Linux utiliza identidades numéricas para controlar o acesso aos recursos. Cada processo executa associado a um UID (User ID), a um GID (Group ID) e a grupos suplementares.

Quando um usuário tenta acessar um arquivo, o kernel verifica as permissões correspondentes à sua identidade.

Isso significa que duas contas comuns, com UIDs diferentes, não deveriam conseguir acessar livremente os arquivos pessoais uma da outra.

Mas existe uma condição: as permissões precisam estar configuradas corretamente.

Uma home com permissão excessivamente aberta pode permitir que outros usuários listem diretórios, leiam arquivos ou obtenham informações que deveriam permanecer privadas.

Uma configuração restritiva comum é:

```bash
chmod 700 "$HOME"
```

Com isso, somente o proprietário pode listar, ler e acessar o conteúdo do diretório.

Para conferir:

```bash
stat -c '%A %U:%G %n' "$HOME"
```

O resultado esperado é algo semelhante a:

```text
drwx------ usuario:usuario /home/usuario
```

Essa permissão não substitui a criptografia de disco, mas reduz a exposição entre contas locais.

**Atenção:** isso não protege seus dados contra `root`, contra um processo executado com seus próprios privilégios ou contra alguém que consiga acessar o disco por fora do sistema em execução.

## 2. Criando uma conta realmente limitada

Uma conta destinada a outra pessoa não precisa fazer parte do grupo administrativo.

No Arch Linux, podemos criar um usuário comum com:

```bash
sudo useradd -m -s /bin/bash visitante
sudo passwd visitante
```

Não adicione essa conta ao grupo `wheel` sem uma necessidade real.

Em instalações que utilizam sudo, esse grupo costuma ser usado para conceder autorização administrativa por meio da configuração do sudoers. A configuração efetiva deve ser conferida em:

```bash
sudo visudo
```

Procure regras que autorizem o grupo `wheel`, por exemplo:

```text
%wheel ALL=(ALL:ALL) ALL
```

Se a conta não precisa administrar o computador, não deve receber esse privilégio.

No NixOS, a criação pode ser declarada em `configuration.nix`:

```nix
{
  users.users.visitante = {
    isNormalUser = true;
    description = "Conta de uso limitado";
    extraGroups = [ ];
  };
}
```

Depois:

```bash
sudo nixos-rebuild switch
```

O ponto importante é não incluir `wheel` ou outros grupos privilegiados sem entender o que eles concedem.

No NixOS, a configuração declarativa também permite manter a definição dos usuários sob controle de versão. Isso facilita auditar alterações e reproduzir a configuração da máquina.

**Não confunda conta separada com ambiente isolado.** Uma conta comum ainda compartilha o mesmo kernel, os mesmos serviços do sistema e boa parte da infraestrutura da máquina.

## 3. KWallet: proteger credenciais não é a mesma coisa que esconder arquivos

O KWallet funciona como um gerenciador de credenciais utilizado pelo ambiente KDE e por aplicações compatíveis.

Ele pode armazenar senhas de Wi-Fi, credenciais de aplicações e outros segredos.

A proteção depende de como a carteira foi configurada.

Uma carteira protegida por senha exige desbloqueio para liberar seu conteúdo. Uma carteira configurada sem senha reduz essa barreira e pode deixar os segredos disponíveis automaticamente aos processos autorizados a utilizar a carteira naquela sessão.

Isso não significa que qualquer usuário local possa abrir a carteira de outra pessoa. As permissões da sessão e os mecanismos de autenticação continuam relevantes.

Mas existe uma diferença entre conveniência e proteção: se o objetivo é dificultar o acesso a credenciais, remover a senha da carteira não ajuda.

Minha recomendação é manter uma senha forte na carteira e evitar desbloqueios automáticos quando a máquina é compartilhada ou pode ficar fisicamente acessível a terceiros.

Também vale lembrar que uma aplicação comprometida executada dentro da sua sessão pode tentar utilizar os recursos aos quais sua sessão já tem acesso. O KWallet não transforma uma sessão comprometida em um ambiente seguro.

## 4. NetworkManager e o armazenamento de senhas Wi-Fi

O NetworkManager oferece diferentes maneiras de armazenar credenciais de rede.

Uma conexão pode manter seus segredos associados ao usuário ou armazená-los como uma conexão de sistema, disponível para diferentes contas.

No caso de conexões de sistema, os perfis normalmente ficam em:

```text
/etc/NetworkManager/system-connections/
```

Esses arquivos podem conter informações sensíveis, como a senha da rede.

Confira as permissões:

```bash
sudo ls -la /etc/NetworkManager/system-connections/
```

Os arquivos devem ser protegidos contra leitura por usuários comuns. Em instalações típicas, são mantidos sob propriedade de `root` e com permissões restritivas.

Um perfil de conexão pode conter algo como:

```ini
[connection]
id=MinhaRede
type=wifi
permissions=

[wifi-security]
key-mgmt=wpa-psk
psk=MINHA_SENHA
```

O campo `permissions=` vazio representa uma conexão de sistema sem restrição de uso a usuários específicos. Isso não significa que todos podem ler o arquivo e extrair a senha.

São duas permissões diferentes: usar a conexão e ler o segredo armazenado.

No KDE, o gerenciamento de credenciais também pode envolver o KWallet e o agente de segredos do NetworkManager. O comportamento depende de como a conexão foi criada e configurada.

Para uma máquina compartilhada, a decisão deve ser consciente:

- Se todos precisam utilizar a mesma rede, uma conexão de sistema pode fazer sentido.
- Se a credencial deve permanecer associada a uma pessoa, prefira o armazenamento vinculado à sessão do usuário.
- Não conceda permissões administrativas apenas para permitir que alguém se conecte ao Wi-Fi.

No NixOS, também é possível configurar o NetworkManager declarativamente, mas isso não elimina a necessidade de controlar quem pode administrar as conexões e acessar os segredos.

## 5. Bloquear o acesso à home não resolve tudo

Uma conta sem privilégios administrativos não deve conseguir ler os arquivos de outra conta quando as permissões estão corretas.

Mas existem outros caminhos de exposição que precisam ser considerados.

**Diretórios compartilhados:** locais como `/tmp`, diretórios de projetos compartilhados e partições externas podem conter arquivos acessíveis a mais de um usuário.

**Sockets e serviços locais:** aplicações podem expor interfaces de comunicação locais. A segurança depende das permissões dos sockets e das políticas dos serviços.

**Processos e sessões:** informações sobre processos podem estar visíveis conforme a configuração do sistema. Além disso, aplicações podem compartilhar dados por serviços de sessão, D-Bus e outros mecanismos.

**Dispositivos:** grupos como `audio`, `video`, `input`, `storage` e outros podem conceder acesso a recursos específicos. Não adicione usuários a grupos por conveniência sem entender o alcance da permissão.

Uma boa política é conceder o mínimo necessário. Se um usuário precisa acessar um dispositivo, conceda o acesso específico, não um conjunto amplo de privilégios.

## 6. Restringindo a execução de programas

Outro cenário comum é permitir que uma pessoa utilize o computador, mas impedir que execute determinadas ferramentas.

O primeiro impulso costuma ser criar um alias no shell:

```bash
alias programa='echo Acesso negado.'
```

Isso não é controle de acesso. O usuário pode chamar o executável pelo caminho absoluto, utilizar outro shell ou executar o programa por uma interface gráfica.

A restrição precisa acontecer no nível do sistema.

![Meme](assets/Meme-AUR.webp)

### Permissões e grupos

Para um executável específico, é possível utilizar um grupo dedicado:

```bash
sudo groupadd programa-users
sudo chown root:programa-users /usr/local/bin/programa
sudo chmod 750 /usr/local/bin/programa
```

A partir daí, somente `root` e os membros do grupo terão permissão de execução.

Para adicionar alguém:

```bash
sudo usermod -aG programa-users usuario
```

A alteração dos grupos normalmente exige uma nova sessão para produzir efeito.

Esse método tem limitações importantes: ele controla a execução daquele arquivo, não necessariamente todas as formas de executar a mesma aplicação. Um usuário pode encontrar outra cópia do programa, um interpretador ou uma alternativa funcional.

Além disso, alterar permissões de arquivos pertencentes a pacotes do sistema pode ser revertido durante uma atualização. Evite tratar alterações manuais em `/usr/bin` como uma política permanente.

### AppArmor e SELinux

Para políticas mais sofisticadas, existem mecanismos de controle de acesso obrigatório, como AppArmor e SELinux.

Eles permitem restringir o que um processo pode acessar mesmo quando o usuário que o executa possui permissões mais amplas.

É possível limitar acesso a arquivos, capacidades e recursos do sistema, dependendo da política aplicada.

A diferença é importante: permissões tradicionais dizem o que um usuário pode fazer com um recurso; mecanismos como AppArmor e SELinux também podem limitar o comportamento de uma aplicação específica.

No Arch Linux, o AppArmor pode ser instalado e configurado, mas não basta instalar o pacote: é necessário habilitar o mecanismo, carregar os perfis e verificar se as aplicações relevantes estão realmente confinadas.

No NixOS, políticas e serviços podem ser definidos declarativamente, facilitando a manutenção da configuração.

### Systemd e isolamento de serviços

O systemd oferece opções de sandboxing que reduzem o acesso de um serviço ao restante do sistema.

Por exemplo:

```ini
[Service]
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
```

Essas opções têm funções diferentes:

- `NoNewPrivileges=true` impede que o processo adquira novos privilégios por mecanismos como bits SUID ou SGID.
- `PrivateTmp=true` fornece diretórios temporários privados ao serviço.
- `ProtectHome=true` torna os diretórios pessoais inacessíveis ao processo.
- `ProtectSystem=strict` monta a hierarquia do sistema como somente leitura para o serviço, respeitando as exceções configuradas.

Não copie essas opções indiscriminadamente para qualquer serviço. Uma aplicação que precisa gravar em determinado diretório ou acessar a home pode deixar de funcionar.

O correto é identificar o que o serviço realmente precisa e conceder somente esses acessos.

## 7. NixOS: transformar a política em configuração

Uma das vantagens do NixOS é que boa parte da configuração do sistema pode ser declarada em um único conjunto de arquivos.

Isso permite manter usuários, grupos, firewall e serviços sob controle de versão.

Um exemplo básico:

```nix
{
  networking.firewall.enable = true;

  users.users.visitante = {
    isNormalUser = true;
    description = "Usuário sem privilégios administrativos";
    extraGroups = [ ];
  };
}
```

O firewall do NixOS já vem habilitado por padrão. Declarar isso explicitamente ajuda a tornar a intenção da configuração visível.

Para aplicar:

```bash
sudo nixos-rebuild switch
```

E verificar o estado:

```bash
sudo systemctl status firewall
```

A disponibilidade e o nome das unidades podem variar conforme a implementação e a versão; também é possível conferir as regras efetivas com as ferramentas do firewall utilizado.

Uma observação importante para desenvolvedores: `nix develop` não é uma sandbox de segurança. Ele prepara um ambiente de desenvolvimento com dependências declaradas, mas não impede que os processos acessem arquivos e recursos do usuário que o iniciou.

Reprodutibilidade não é isolamento. São propriedades diferentes.

Se você precisa executar código de terceiros que não merece confiança, considere uma VM ou um ambiente de isolamento apropriado. Um shell de desenvolvimento não foi projetado para substituir isso.

## 8. Arch Linux: controle explícito exige manutenção

O Arch Linux oferece controle direto sobre os componentes instalados e a configuração do sistema. Isso é útil, mas também significa que parte importante da política de segurança depende das escolhas do administrador.

Mantenha o sistema atualizado:

```bash
sudo pacman -Syu
```

Verifique os usuários e grupos:

```bash
getent passwd
getent group
```

Confira serviços habilitados:

```bash
systemctl list-unit-files --state=enabled
```

E serviços em execução:

```bash
systemctl --type=service --state=running
```

Não habilite serviços apenas porque algum tutorial recomenda. Cada daemon ativo representa código executando com algum nível de acesso ao sistema.

Se você não utiliza SSH, por exemplo, não existe motivo para manter um servidor SSH habilitado e exposto.

O mesmo raciocínio vale para serviços de compartilhamento, servidores de desenvolvimento, bancos de dados e interfaces de administração.

No Arch, a simplicidade da instalação não significa que o sistema esteja automaticamente endurecido. É necessário revisar o que foi instalado, o que está ativo e quais permissões foram concedidas.

## 9. Acesso físico e criptografia de disco

Existe um limite importante para o modelo multiusuário: ele pressupõe que o sistema operacional está em execução e controlando o acesso aos arquivos.

Se alguém consegue remover o disco, iniciar outro sistema operacional ou acessar os dados por um ambiente externo, as permissões tradicionais do Linux deixam de ser uma barreira suficiente.

Por isso, notebooks que armazenam informações sensíveis deveriam utilizar criptografia de disco, normalmente com LUKS no ecossistema Linux.

A criptografia protege os dados em repouso quando o computador está desligado ou quando o volume permanece bloqueado.

Ela não impede que um usuário autorizado leia os arquivos enquanto o sistema está desbloqueado, nem protege automaticamente contra malware executado dentro de uma sessão legítima.

É uma camada diferente, para uma ameaça diferente.

## 10. Uma política prática para máquinas compartilhadas

Para reduzir a exposição entre usuários, eu começaria com estas medidas:

1. Criar uma conta individual para cada pessoa.
2. Não conceder `sudo` ou acesso ao grupo `wheel` sem necessidade.
3. Manter as permissões da home restritas, normalmente `700`.
4. Proteger credenciais no KWallet com uma senha.
5. Revisar como o NetworkManager armazena as senhas de rede.
6. Evitar adicionar usuários a grupos privilegiados sem necessidade.
7. Restringir serviços e aplicações com permissões e políticas apropriadas.
8. Manter kernel, bibliotecas e serviços atualizados.
9. Reduzir a quantidade de serviços expostos à rede.
10. Utilizar criptografia de disco quando o acesso físico ao equipamento fizer parte do cenário de ameaça.

## Conclusão

O modelo de permissões do Linux é poderoso, mas depende de uma administração coerente.

Criar uma segunda conta não transforma automaticamente o computador em um ambiente seguro. Se você concede privilégios administrativos, compartilha credenciais ou deixa diretórios e serviços expostos, a separação entre usuários perde boa parte do seu valor.

Arch Linux e NixOS oferecem ferramentas suficientes para construir uma política de acesso bastante restritiva. A diferença está na forma de administrar: no Arch, boa parte das decisões é feita diretamente no sistema; no NixOS, muitas delas podem ser declaradas e reproduzidas.

O objetivo não é tornar o computador impossível de comprometer. Isso não existe.

O objetivo é reduzir o que pode ser alcançado quando uma conta, uma aplicação ou um serviço é comprometido. Um usuário não precisa ter acesso à sua home para navegar na internet. Um processo não precisa de acesso irrestrito ao sistema para executar sua função. E uma aplicação não precisa de privilégios administrativos só porque seu instalador pediu.

**Segurança começa quando cada usuário, serviço e processo recebe apenas o acesso que realmente precisa.**

## Fontes e documentação

- [ArchWiki — Users and groups](https://wiki.archlinux.org/title/Users_and_groups)
- [ArchWiki — File permissions and attributes](https://wiki.archlinux.org/title/File_permissions_and_attributes)
- [ArchWiki — NetworkManager](https://wiki.archlinux.org/title/NetworkManager)
- [ArchWiki — AppArmor](https://wiki.archlinux.org/title/AppArmor)
- [NixOS Manual](https://nixos.org/manual/nixos/stable/)
- [NixOS Wiki — User management](https://wiki.nixos.org/wiki/User_management)
- [NixOS Wiki — Security](https://wiki.nixos.org/wiki/Security)
- [systemd.exec — Execution environment configuration](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)
