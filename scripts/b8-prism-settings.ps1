# Settings as a user has them: a server, a light and a sensor.
$dir = Join-Path $env:APPDATA 'PrismDesktop'; New-Item -ItemType Directory -Force $dir | Out-Null
@{ home_assistant = @{ url = 'http://127.0.0.1:8123'; token = 'test-token' }; welcome_shown = $true
   appearance = @{ theme = 'dark'; design = 'new'; language = 'en'; rows = 2; cols = 4; show_on_startup = $true; pages = 1; pin_window = $true; tray_position = 'bottom' }
   buttons = @(@{ type = 'switch'; entity_id = 'light.kitchen'; label = 'Kitchen'; row = 0; col = 0; page = 0 }, @{ type = 'widget'; entity_id = 'sensor.room'; label = 'Room'; row = 0; col = 1; page = 0 })
} | ConvertTo-Json -Depth 5 | Set-Content "$dir\config.json" -Encoding utf8NoBOM
