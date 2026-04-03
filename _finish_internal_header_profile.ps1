$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$templates = @(
  'templates/configuracao.html',
  'templates/config_profissionais.html',
  'templates/config_horarios.html',
  'templates/config_notificacoes.html',
  'templates/config_comissoes.html',
  'templates/config_empresa.html',
  'templates/config_usuarios.html',
  'templates/config_comissoes_acesso.html'
)

$rightCluster = @'
        <div class="internal-header-right">
            {% include '_header_profile_controls.html' %}
            <img class="icone" src="{{ url_for('static', filename='icon/icone.png') }}" alt="Goagendy">
        </div>
'@

$iconBeforeNavPattern = '(?s)\s*(?:<a href="\{\{ url_for\(''init''\) \}\}">\s*)?<img class="icone"[^>]*>(?:\s*</a>)?\s*(?=<nav class="menu-lateral")'

foreach ($file in $templates) {
  $path = Resolve-Path $file
  $content = [System.IO.File]::ReadAllText($path)
  $content = [regex]::Replace($content, $iconBeforeNavPattern, "`r`n", 1)
  if (-not $content.Contains('internal-header-right')) {
    $content = $content.Replace('</header>', $rightCluster + "`r`n    </header>")
  }
  [System.IO.File]::WriteAllText($path, $content, $utf8NoBom)
}
