---
title: Menos exposição, mais controle: hardening no Arch Linux e NixOS
date: 2026-11-19
description: Um guia prático para reduzir a superfície de ataque no Arch Linux e NixOS, com configurações de firewall, systemd, isolamento de processos, DNS e ambientes de desenvolvimento.
tags: Linux, Arch Linux, NixOS, Segurança, Hardening
authorship: ai-assisted
categories: Artigos
---

![Capa do Post](assets/capas/Menos-Exposição--Mais-Controle.png)

# Menos exposição, mais controle

Existe um problema recorrente na maneira como as pessoas tratam segurança em seus computadores: elas confundem privacidade com proteção, ferramentas com configurações e complexidade com segurança.

Instalar uma VPN não impede que uma aplicação vulnerável comprometa seu sistema. Utilizar DNS criptografado não impede que um serviço escute em uma interface de rede pública. Criptografar o disco não protege seus arquivos enquanto a sessão está aberta e o usuário está autenticado.

Essas tecnologias resolvem problemas diferentes.

Se você utiliza Linux como estação de trabalho, desenvolve software ou mantém serviços locais, precisa olhar para uma questão mais fundamental: **quanto do seu sistema está acessível, quais processos possuem privilégios e o que aconteceria se uma aplicação fosse comprometida?**

É aí que entra o hardening.

Hardening é o processo de reduzir recursos desnecessários, restringir permissões, limitar serviços e dificultar que uma falha em determinado componente comprometa o restante do sistema.

Neste artigo, o foco será Arch Linux e NixOS. Não porque sejam imunes a vulnerabilidades, mas porque oferecem controle suficiente para construir ambientes bastante específicos.

A proposta é trabalhar com três objetivos:

1. Reduzir a superfície de ataque exposta à rede.
2. Limitar os privilégios e os recursos disponíveis para cada processo.
3. Separar o ambiente de desenvolvimento dos dados e recursos pessoais.

## 1. Mapeie sua superfície de ataque

Não faz sentido começar instalando ferramentas sem saber o que precisa ser protegido.

Primeiro, descubra quais serviços estão ativos, quais são iniciados durante o boot e quais portas estão abertas.

```bash
# Serviços em execução
systemctl list-units --type=service --state=running

# Serviços habilitados para iniciar no boot
systemctl list-unit-files --state=enabled

# Portas TCP e UDP em escuta
sudo ss -lntup

# Sockets ativos do systemd
systemctl list-sockets
```

O último comando é especialmente interessante: nem todo serviço precisa estar executando continuamente para aceitar conexões. O systemd pode ativar um serviço sob demanda por meio de um socket.

Ao examinar o resultado de `ss`, preste atenção aos endereços de escuta.

```text
127.0.0.1:3000
```

O serviço está disponível apenas pelo loopback IPv4.

```text
0.0.0.0:3000
```

O serviço está escutando em todas as interfaces IPv4.

```text
[::]:3000
```

O serviço está escutando em todas as interfaces IPv6. Dependendo da configuração do sistema, isso também pode envolver conexões IPv4.

Para um desenvolvedor, essa diferença é importante. Um servidor de desenvolvimento, uma API local ou um painel administrativo não precisa necessariamente ficar acessível para todos os dispositivos conectados à rede.

Por exemplo, em ferramentas que aceitam esse parâmetro:

```bash
npm run dev -- --host 127.0.0.1
```

O objetivo é restringir o serviço à própria máquina.

Isso não substitui o firewall. São duas camadas diferentes: uma controla onde a aplicação escuta; a outra controla quais pacotes podem atravessar a política de filtragem do sistema.

**Uma porta que não precisa estar aberta não deveria estar aberta.**

## 2. Arch Linux: configure o firewall com nftables

O Arch oferece os recursos de filtragem do Netfilter, mas não ativa um firewall automaticamente para atender às necessidades específicas de cada usuário.

Uma opção é utilizar nftables, que substitui a antiga abordagem baseada em iptables e oferece uma interface unificada para filtragem de pacotes IPv4 e IPv6.

Instale:

```bash
sudo pacman -S nftables
```

Crie ou edite:

```bash
sudo nano /etc/nftables.conf
```

Uma configuração inicial para uma estação de trabalho que não precisa receber conexões externas pode ser:

```nft
#!/usr/bin/nft -f

flush ruleset

table inet filter {
    chain input {
        type filter hook input priority filter;
        policy drop;

        # Loopback
        iifname "lo" accept

        # Conexões já estabelecidas
        ct state established,related accept

        # Pacotes inválidos
        ct state invalid drop

        # ICMP e ICMPv6
        # Necessários para diagnóstico e funcionamento correto
        # de recursos de rede, incluindo IPv6.
        meta l4proto { icmp, ipv6-icmp } accept
    }

    chain forward {
        type filter hook forward priority filter;
        policy drop;
    }

    chain output {
        type filter hook output priority filter;
        policy accept;
    }
}
```

Antes de aplicar, valide a sintaxe:

```bash
sudo nft -c -f /etc/nftables.conf
```

Se não houver erros:

```bash
sudo systemctl enable --now nftables
```

Confira o resultado:

```bash
sudo nft list ruleset
```

Essa configuração adota uma política de entrada restritiva, permite conexões já estabelecidas e não bloqueia as conexões de saída.

Ela é um ponto de partida, não uma política universal.

Se você utiliza SSH, compartilhamento de arquivos, máquinas virtuais, containers ou serviços de rede, precisará criar exceções específicas. Também tenha cuidado com o `flush ruleset`: ele remove as regras existentes e pode interferir com ferramentas que gerenciam suas próprias regras, como alguns ambientes de containers e outros firewalls.

### Liberando somente o necessário

Se você realmente precisa receber conexões SSH, pode adicionar uma regra específica:

```nft
tcp dport 22 ct state new accept
```

Se o SSH deve ser acessível somente pela rede local, é melhor restringir também a interface ou a faixa de endereços de origem.

Por exemplo:

```nft
iifname "enp3s0" ip saddr 192.168.1.0/24 tcp dport 22 accept
```

Substitua `enp3s0` e a faixa de endereços pelos valores da sua rede.

Não abra a porta 22 simplesmente porque algum tutorial mandou. Se você não utiliza SSH, não existe motivo para disponibilizá-lo.

## 3. NixOS: firewall declarativo

No NixOS, o firewall já vem habilitado por padrão. A vantagem é que podemos registrar a política diretamente na configuração do sistema.

No `/etc/nixos/configuration.nix`:

```nix
{
  networking.firewall = {
    enable = true;

    allowedTCPPorts = [
      # Adicione somente serviços necessários.
      # 443
    ];

    allowedUDPPorts = [
      # Exemplo: serviços que realmente precisam de UDP.
    ];
  };

  networking.nftables.enable = true;
}
```

A configuração acima mantém o firewall habilitado, utiliza nftables como backend e não libera portas adicionais.

Para disponibilizar um servidor HTTPS, por exemplo:

```nix
{
  networking.firewall.allowedTCPPorts = [
    443
  ];
}
```

Aplique:

```bash
sudo nixos-rebuild switch
```

Verifique as regras:

```bash
sudo nft list ruleset
```

Existe um detalhe importante: habilitar o serviço OpenSSH no NixOS também abre a porta TCP 22 no firewall padrão. Portanto, não basta observar a lista de portas permitidas manualmente. É necessário entender quais opções de serviços estão adicionando regras automaticamente.

A configuração declarativa ajuda porque torna essas decisões visíveis. Você consegue revisar o que está sendo habilitado antes de reconstruir o sistema.

## 4. Restrinja os serviços com systemd

Um dos recursos mais subutilizados do Linux é o isolamento oferecido pelo systemd.

Muitos serviços são executados com acesso a diretórios, dispositivos e recursos do kernel que não precisam utilizar para cumprir sua função.

Se um serviço for comprometido, esse acesso desnecessário pode aumentar o impacto da exploração.

O systemd possui diversas opções de sandboxing que permitem limitar esses recursos.

Primeiro, avalie o serviço:

```bash
systemd-analyze security nome-do-servico
```

O resultado apresenta uma avaliação de exposição baseada nas propriedades de isolamento da unidade.

Não interprete a pontuação como uma certificação de segurança. Ela é um indicador para encontrar oportunidades de hardening, não uma prova de que o serviço é seguro.

### Exemplo de restrições

Considere um serviço que precisa executar uma aplicação, mas não deve modificar o restante do sistema de arquivos.

Um conjunto inicial de restrições seria:

```ini
[Service]
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
LockPersonality=true
```

O que cada opção faz?

| Opção | Efeito |
|---|---|
| `NoNewPrivileges` | Impede que o processo adquira novos privilégios por mecanismos como bits SUID e SGID. |
| `PrivateTmp` | Fornece diretórios temporários isolados para o serviço. |
| `ProtectSystem=strict` | Torna a hierarquia do sistema de arquivos somente leitura para o serviço, com exceções específicas. |
| `ProtectHome` | Restringe o acesso aos diretórios pessoais. |
| `PrivateDevices` | Limita o acesso aos dispositivos disponíveis ao processo. |
| `ProtectKernelTunables` | Restringe alterações em parâmetros do kernel. |
| `ProtectKernelModules` | Impede alterações na configuração de módulos do kernel. |
| `ProtectControlGroups` | Restringe alterações na hierarquia de cgroups. |
| `RestrictSUIDSGID` | Impede a criação de arquivos com bits SUID e SGID. |
| `LockPersonality` | Restringe alterações na personalidade de execução do processo. |

Essas opções não devem ser aplicadas cegamente.

Uma aplicação que precisa gravar em `/var/lib/minha-aplicacao` deixará de funcionar se não receber permissão explícita para isso.

Nesse caso, adicione:

```ini
ReadWritePaths=/var/lib/minha-aplicacao
```

O ideal é conceder escrita somente aos diretórios que realmente precisam ser modificados.

No Arch, você pode aplicar essas alterações sem modificar diretamente o arquivo original do pacote:

```bash
sudo systemctl edit nome-do-servico
```

O systemd criará um override para a unidade.

Depois:

```bash
sudo systemctl daemon-reload
sudo systemctl restart nome-do-servico
```

E verifique novamente:

```bash
systemd-analyze security nome-do-servico
```

### Aplicando no NixOS

No NixOS, podemos declarar as mesmas restrições:

```nix
{
  systemd.services.minha-aplicacao = {
    serviceConfig = {
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateDevices = true;

      ProtectKernelTunables = true;
      ProtectKernelModules = true;
      ProtectControlGroups = true;

      RestrictSUIDSGID = true;
      LockPersonality = true;

      ReadWritePaths = [
        "/var/lib/minha-aplicacao"
      ];
    };
  };
}
```

Aplique com:

```bash
sudo nixos-rebuild switch
```

Essa abordagem é interessante porque as restrições passam a fazer parte da configuração versionada do sistema.

Você pode revisar as mudanças, comparar commits e reconstruir o ambiente sem depender de alterações manuais esquecidas em algum arquivo de configuração.

**O isolamento não impede que uma aplicação seja explorada. Ele limita o que essa aplicação pode alcançar depois que algo dá errado.**

## 5. Reduza a exposição do kernel

Além dos serviços, o próprio kernel oferece parâmetros que podem reduzir algumas possibilidades de abuso.

Um exemplo é o acesso a informações de depuração e endereços internos do kernel.

No Arch, crie:

```bash
sudo nano /etc/sysctl.d/99-hardening.conf
```

Adicione:

```ini
# Restringe a exposição de endereços do kernel
kernel.kptr_restrict = 2

# Restringe o acesso ao buffer de mensagens do kernel
kernel.dmesg_restrict = 1

# Restringe inspeção de processos via ptrace
kernel.yama.ptrace_scope = 1

# Proteções contra hardlinks e symlinks
fs.protected_hardlinks = 1
fs.protected_symlinks = 1
```

Aplique:

```bash
sudo sysctl --system
```

No NixOS, as mesmas configurações podem ser declaradas:

```nix
{
  boot.kernel.sysctl = {
    "kernel.kptr_restrict" = 2;
    "kernel.dmesg_restrict" = 1;
    "kernel.yama.ptrace_scope" = 1;

    "fs.protected_hardlinks" = 1;
    "fs.protected_symlinks" = 1;
  };
}
```

Esses parâmetros não corrigem vulnerabilidades do kernel nem substituem atualizações. Eles restringem determinados caminhos de acesso e exposição de informações.

Também podem afetar ferramentas de depuração, monitoramento e desenvolvimento. Se você trabalha com debugging de baixo nível, investigue os efeitos antes de aplicá-los indiscriminadamente.

## 6. DNS: criptografia não é anonimato

O DNS tradicional pode revelar a um observador de rede quais domínios estão sendo consultados.

DNSCrypt e DNS-over-TLS são alternativas para proteger o transporte entre o cliente e o resolvedor.

Isso reduz a possibilidade de terceiros na rede observarem ou modificarem consultas DNS durante o trânsito.

Mas existe uma diferença entre proteger o transporte e esconder sua atividade.

O resolvedor escolhido ainda pode conhecer as consultas recebidas. Além disso, DNS criptografado não esconde os endereços IP acessados, não impede rastreamento pelo navegador e não substitui HTTPS.

### DNSCrypt no Arch

Instale:

```bash
sudo pacman -S dnscrypt-proxy
```

A configuração principal normalmente fica em:

```text
/etc/dnscrypt-proxy/dnscrypt-proxy.toml
```

Examine as opções de resolvedores e escolha servidores de acordo com sua política de confiança.

Depois, habilite o serviço:

```bash
sudo systemctl enable --now dnscrypt-proxy
```

O próximo passo é integrar o resolvedor ao gerenciador de rede utilizado na máquina.

Não edite `/etc/resolv.conf` sem verificar quem o administra. Em sistemas que utilizam NetworkManager ou systemd-resolved, esse arquivo pode ser gerado automaticamente e suas alterações podem desaparecer.

Verifique:

```bash
readlink -f /etc/resolv.conf
resolvectl status
```

A integração precisa ser feita de acordo com a configuração real do resolvedor e do gerenciador de rede.

### DNS no NixOS

O NixOS permite declarar a utilização de resolvedores diretamente na configuração.

Por exemplo, para utilizar DNS-over-TLS com systemd-resolved:

```nix
{
  services.resolved = {
    enable = true;

    settings.Resolve = {
      DNS = [
        "1.1.1.1"
      ];

      DNSOverTLS = "yes";
    };
  };
}
```

Esse é um exemplo de resolvedor e política de transporte, não uma recomendação universal de provedor. Escolha o resolvedor considerando sua política de privacidade e confiança.

Depois de reconstruir o sistema:

```bash
sudo nixos-rebuild switch
```

Verifique:

```bash
resolvectl status
```

Não misture configurações conflitantes de NetworkManager, systemd-resolved e arquivos `resolv.conf` gerados manualmente. Uma configuração DNS criptografada que não está sendo utilizada é apenas decoração.

## 7. VPN: saiba o que você está transferindo

VPN é útil, mas existe uma quantidade absurda de desinformação sobre o que ela realmente oferece.

Uma VPN cria um túnel entre seu dispositivo e um servidor remoto. Isso pode proteger o tráfego contra observação local e alterar o endereço IP público visto pelos serviços acessados.

Mas você passa a confiar no operador da VPN para parte da sua conectividade.

Ela não protege contra:

- Malware executado localmente.
- Aplicações com permissões excessivas.
- Vazamento de credenciais.
- Rastreamento por cookies e fingerprinting.
- Vulnerabilidades no navegador.
- Serviços locais expostos na rede.
- Um servidor VPN comprometido.

Se utilizar WireGuard, instale as ferramentas:

```bash
sudo pacman -S wireguard-tools
```

Uma configuração pode ser ativada com:

```bash
sudo wg-quick up wg0
```

Para verificar:

```bash
sudo wg show
ip route
```

Não presuma que a VPN está protegendo todo o tráfego apenas porque a interface foi ativada. Verifique as rotas, DNS e comportamento de IPv6. Um túnel configurado incorretamente pode deixar parte das conexões fora dele.

No NixOS, é possível declarar interfaces WireGuard na configuração do sistema, mantendo chaves privadas fora do Nix Store. Esse último detalhe é importante e será tratado mais adiante.

## 8. Desenvolvedores: o ambiente de trabalho também precisa de isolamento

Se você desenvolve software, sua máquina provavelmente possui acesso a repositórios, tokens, chaves SSH, credenciais de APIs, bancos de dados e ambientes de produção.

Isso muda bastante o cenário.

Um projeto comprometido pode executar scripts durante a instalação de dependências, acionar ferramentas de build ou explorar permissões concedidas ao processo de desenvolvimento.

O problema não é apenas a aplicação que você está construindo. É tudo aquilo que o ambiente de desenvolvimento consegue acessar.

### Arch: cuidado com o AUR e scripts de construção

O AUR é extremamente útil, mas não deve ser tratado como um repositório oficial com o mesmo processo de revisão dos pacotes mantidos pela equipe do Arch.

Antes de construir um pacote:

```bash
git clone https://aur.archlinux.org/nome-do-pacote.git
cd nome-do-pacote
```

Examine:

```bash
less PKGBUILD
```

Preste atenção especialmente a:

- `source`: de onde vêm os arquivos utilizados na construção.
- `prepare()`: quais alterações são feitas antes da compilação.
- `build()`: quais comandos são executados durante a construção.
- `package()`: quais arquivos serão instalados.
- URLs e hashes das fontes.
- Scripts auxiliares e dependências externas.

Depois de revisar:

```bash
makepkg -si
```

Não execute `makepkg` como root. O processo de construção deve ocorrer com um usuário comum, deixando a instalação privilegiada para a etapa apropriada.

Um PKGBUILD pode executar comandos durante a construção. Instalar um pacote sem examinar o que será executado significa entregar a esse código a confiança que você deveria ter avaliado antes.

### NixOS: ambientes reproduzíveis não são ambientes isolados

O NixOS oferece uma ferramenta muito útil para desenvolvedores: os ambientes declarativos.

Com flakes, por exemplo, você pode definir dependências específicas para um projeto e disponibilizá-las por meio de `nix develop`.

Um `flake.nix` simples:

```nix
{
  description = "Ambiente de desenvolvimento";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
    in {
      devShells.${system}.default = pkgs.mkShell {
        packages = with pkgs; [
          git
          gcc
          gnumake
          pkg-config
        ];
      };
    };
}
```

Entre no ambiente:

```bash
nix develop
```

Isso permite que o projeto declare suas dependências sem precisar instalar tudo globalmente no sistema.

Mas existe uma distinção importante:

**Um ambiente reproduzível não é necessariamente um ambiente seguro.**

`nix develop` organiza dependências e ferramentas. Ele não impede que um processo dentro do ambiente leia seus arquivos pessoais, utilize suas credenciais ou acesse a rede.

Se você executar código não confiável, ainda precisará de isolamento adicional.

### Containers rootless

Podman permite executar containers sem depender de um daemon central executado como root.

No Arch:

```bash
sudo pacman -S podman
```

Um exemplo simples:

```bash
podman run --rm -it \
  --userns=keep-id \
  docker.io/library/alpine:latest
```

Para projetos, prefira containers com volumes explicitamente definidos, sem montar automaticamente todo o diretório pessoal.

Evite opções como:

```bash
--privileged
```

E tenha cuidado com montagens como:

```bash
-v $HOME:/host
```

Um container que recebe acesso ao diretório pessoal pode alcançar muito mais do que você pretendia permitir.

Também evite compartilhar o socket do Docker com aplicações não confiáveis. O acesso ao daemon Docker pode equivaler, na prática, a acesso privilegiado ao host.

Containers compartilham o kernel da máquina hospedeira. São úteis para separar dependências e limitar recursos, mas não oferecem a mesma fronteira de isolamento de uma máquina virtual.

Para testar código desconhecido, scripts suspeitos ou projetos que executam ferramentas de terceiros, uma VM descartável é uma escolha mais apropriada.

## 9. Nix Store e gerenciamento de segredos

Aqui existe um detalhe especialmente importante para quem utiliza NixOS.

O Nix Store armazena derivations e seus resultados em caminhos como:

```text
/nix/store/
```

Esse armazenamento é projetado para manter artefatos identificáveis e reproduzíveis. Não deve ser utilizado como cofre de senhas.

Se você colocar uma senha diretamente em uma configuração Nix, ela poderá acabar incorporada a arquivos ou derivations acessíveis no Store.

Por exemplo, evite:

```nix
{
  services.example.password = "minha-senha-secreta";
}
```

O problema não é a sintaxe. É o destino do valor.

Para lidar com segredos, considere ferramentas como:

- **sops-nix:** permite integrar arquivos de segredos criptografados à configuração NixOS.
- **agenix:** utiliza arquivos criptografados e identidades autorizadas para disponibilizar segredos no sistema.

Essas ferramentas ajudam a evitar que os valores secretos sejam incorporados diretamente às configurações públicas ou ao Nix Store.

Mas elas não eliminam a necessidade de proteger as chaves privadas utilizadas para descriptografar os segredos.

No Arch, o princípio é o mesmo: mantenha credenciais fora do repositório, restrinja permissões dos arquivos e evite armazenar tokens em scripts, histórico do shell ou arquivos de configuração compartilhados.

Um `.env` não é um mecanismo de criptografia. É apenas um arquivo. Se o usuário ou processo errado consegue lê-lo, o segredo está exposto.

## 10. AppArmor e controle de acesso por aplicação

Outra camada interessante é o uso de Linux Security Modules (LSM).

O AppArmor permite definir políticas de acesso por aplicação. Em vez de depender somente das permissões tradicionais de usuário e grupo, você pode restringir quais arquivos, diretórios e recursos um programa pode acessar.

No Arch:

```bash
sudo pacman -S apparmor
```

Habilite o serviço:

```bash
sudo systemctl enable --now apparmor
```

A ativação efetiva do AppArmor depende também de o módulo estar habilitado no kernel e de sua inclusão na lista de LSMs durante a inicialização.

Verifique:

```bash
cat /sys/kernel/security/lsm
```

E confira os perfis carregados:

```bash
sudo aa-status
```

O AppArmor é especialmente útil quando você deseja restringir aplicações específicas, mas exige manutenção de perfis. Um perfil mal configurado pode bloquear operações legítimas ou deixar permissões excessivas.

Não basta instalar o pacote e presumir que todos os programas passaram a executar isolados.

## 11. Criptografia de disco e proteção dos dados em repouso

Firewall, sandboxing e controle de serviços protegem partes diferentes do sistema. Mas existe outro cenário: alguém obtém acesso físico ao seu computador.

Se o disco estiver desprotegido, retirar o armazenamento da máquina pode ser suficiente para acessar os dados.

Para notebooks e estações de trabalho com informações sensíveis, considere criptografia integral do disco com LUKS.

A configuração costuma ser feita durante a instalação, utilizando ferramentas como `cryptsetup`.

Em instalações com LUKS, os dados permanecem criptografados enquanto o volume está bloqueado. Depois de desbloqueado, os processos autorizados pelo sistema podem acessar os arquivos normalmente.

Isso significa que criptografia de disco não substitui controle de acesso, proteção da sessão ou gerenciamento de segredos.

Ela protege principalmente contra acesso offline ao armazenamento.

Também mantenha backups criptografados e teste a restauração. Um backup que nunca foi restaurado é apenas uma hipótese de recuperação.

## 12. Um roteiro prático de hardening

Não tente aplicar todas as medidas de uma vez. Faça mudanças progressivas, valide o funcionamento e mantenha uma forma de recuperação.

Uma ordem razoável para uma estação de trabalho:

**Etapa 1: inventário**

- [ ] Identificar serviços ativos e habilitados.
- [ ] Verificar portas em escuta com `ss`.
- [ ] Identificar serviços que não precisam iniciar no boot.
- [ ] Verificar quais aplicações aceitam conexões fora do loopback.

**Etapa 2: rede**

- [ ] Configurar firewall.
- [ ] Revisar regras de entrada e saída.
- [ ] Limitar serviços às interfaces necessárias.
- [ ] Verificar IPv4, IPv6 e DNS.
- [ ] Revisar o comportamento da VPN, caso utilize.

**Etapa 3: processos**

- [ ] Avaliar serviços com `systemd-analyze security`.
- [ ] Aplicar restrições de sandbox aos serviços compatíveis.
- [ ] Remover privilégios desnecessários.
- [ ] Avaliar AppArmor ou outra política LSM.

**Etapa 4: desenvolvimento**

- [ ] Revisar PKGBUILDs antes de instalar pacotes do AUR.
- [ ] Evitar executar ferramentas de build como root.
- [ ] Separar dependências por projeto.
- [ ] Não disponibilizar credenciais automaticamente para containers.
- [ ] Utilizar VMs descartáveis para código não confiável.
- [ ] Manter segredos fora do Git e do Nix Store.

**Etapa 5: recuperação**

- [ ] Manter backups criptografados.
- [ ] Testar a restauração.
- [ ] Guardar cópias das configurações.
- [ ] Documentar as exceções de firewall e sandbox.
- [ ] Manter um procedimento de recuperação caso uma atualização ou regra impeça o boot ou a conexão.

## Conclusão

Arch Linux e NixOS permitem construir estações de trabalho bastante controladas, mas oferecem caminhos diferentes.

No Arch, o usuário assume diretamente a responsabilidade pela instalação, configuração e manutenção de boa parte dos componentes. Isso oferece flexibilidade, mas também exige atenção constante ao que é instalado e executado.

No NixOS, a configuração declarativa facilita documentar, revisar e reconstruir o estado do sistema. É uma vantagem importante para quem deseja manter ambientes consistentes e auditáveis. Porém, reprodutibilidade não significa isolamento, e uma configuração declarativa ainda pode declarar algo inseguro.

A segurança de uma estação de trabalho não depende de quantas ferramentas estão instaladas. Depende de quais recursos cada processo consegue acessar, quais serviços estão expostos e quanto dano uma aplicação comprometida pode causar.

Um desenvolvedor não deveria entregar automaticamente suas chaves SSH, credenciais de produção, diretório pessoal e acesso administrativo para cada ferramenta que executa.

Um usuário não deveria manter serviços ativos sem saber por que estão ali.

E nenhum dos dois deveria confundir conveniência com necessidade.

**Reduzir a superfície de ataque não significa desconfiar de tudo. Significa não conceder acesso que não precisa existir.**

---

## Referências

- [ArchWiki — Security](https://wiki.archlinux.org/title/Security)
- [ArchWiki — nftables](https://wiki.archlinux.org/title/Nftables)
- [ArchWiki — AppArmor](https://wiki.archlinux.org/title/AppArmor)
- [ArchWiki — systemd/Sandboxing](https://wiki.archlinux.org/title/Systemd/Sandboxing)
- [NixOS Wiki — Security](https://wiki.nixos.org/wiki/Security)
- [NixOS Wiki — Firewall](https://wiki.nixos.org/wiki/Firewall)
- [NixOS Wiki — Systemd Hardening](https://wiki.nixos.org/wiki/Systemd/Hardening)
- [NixOS Manual](https://nixos.org/manual/nixos/stable/)
- [systemd.exec — Documentação oficial](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)
- [sops-nix](https://github.com/Mic92/sops-nix)
- [agenix](https://github.com/ryantm/agenix)
