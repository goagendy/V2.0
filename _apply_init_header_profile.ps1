$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$internalTemplates = @(
  'templates/agenda.html',
  'templates/clientes.html',
  'templates/servicos.html',
  'templates/checkout.html',
  'templates/crm.html',
  'templates/relatorios.html',
  'templates/despesas.html',
  'templates/dashboard.html',
  'templates/configuracao.html',
  'templates/config_profissionais.html',
  'templates/config_horarios.html',
  'templates/config_status.html',
  'templates/config_notificacoes.html',
  'templates/config_comissoes.html',
  'templates/config_empresa.html',
  'templates/config_usuarios.html',
  'templates/config_comissoes_acesso.html',
  'templates/tutorial.html'
)

$rightCluster = @'
        <div class="internal-header-right">
            {% include '_header_profile_controls.html' %}
            <img class="icone" src="{{ url_for('static', filename='icon/icone.png') }}" alt="Goagendy">
        </div>
'@

$iconPattern = '(?s)(</nav>\s*)(?:<a[^>]*>\s*)?<img class="icone"[^>]*>(?:\s*</a>)?'
$initRightPattern = '(?s)<div class="init-header__right">.*?<img class="icone"[^>]*>\s*</div>'
$initRightReplacement = @'
        <div class="init-header__right">
        {% include '_header_profile_controls.html' %}
        <img class="icone" src="{{ url_for('static', filename='icon/icone.png') }}" alt="Goagendy">
        </div>
'@

$initPath = Resolve-Path 'templates/init.html'
$initContent = [System.IO.File]::ReadAllText($initPath)
$initContent = [regex]::Replace($initContent, $initRightPattern, $initRightReplacement, 1)
[System.IO.File]::WriteAllText($initPath, $initContent, $utf8NoBom)

foreach ($file in $internalTemplates) {
  $path = Resolve-Path $file
  $content = [System.IO.File]::ReadAllText($path)
  if ($content.Contains('internal-header-right')) {
    continue
  }
  $content = [regex]::Replace($content, $iconPattern, {
    param($m)
    return $m.Groups[1].Value + $rightCluster
  }, 1)
  [System.IO.File]::WriteAllText($path, $content, $utf8NoBom)
}
