function detectPlatform(browser, hints) {
  const ua = browser.userAgent
  const platform = browser.userAgentData?.platform || browser.platform || ''
  if (/android|iphone|ipad|ipod|cros/i.test(ua) || browser.userAgentData?.mobile ||
      (/mac/i.test(platform) && browser.maxTouchPoints > 1)) return null

  if (/steam[ _-]?(deck|os)/i.test([platform, ua, hints.model].join(' '))) return 'deck'
  if (/mac/i.test(platform) || /Macintosh/i.test(ua)) {
    // Intel in the legacy user agent is also reported by Apple Silicon Macs.
    if (hints.architecture === 'arm' || /arm64|aarch64/i.test(platform)) return 'mac-arm'
    if (hints.architecture === 'x86') return 'mac-intel'
    return 'mac'
  }
  if (hints.bitness === '32' || /i[3-6]86/i.test(platform)) return null
  if (/^win/i.test(platform) || /Windows NT/i.test(ua)) return 'windows'
  if (/linux/i.test(platform + ' ' + ua)) {
    if (hints.architecture === 'arm' || /arm|aarch64/i.test(platform + ' ' + ua)) return null
    if (hints.architecture === 'x86' || /x86_64|amd64|x64/i.test(platform + ' ' + ua)) return 'linux'
  }
  return null
}

async function recommendDownload() {
  let hints = {}
  try {
    if (navigator.userAgentData?.getHighEntropyValues) {
      hints = await navigator.userAgentData.getHighEntropyValues(['architecture', 'bitness', 'model'])
    }
  } catch {
    // Some browsers restrict device details.
  }
  const os = detectPlatform(navigator, hints)
  const quick = document.querySelector('#quick-download')
  const help = document.querySelector('#platform-help')
  if (!os) return
  if (os === 'mac') {
    quick.firstElementChild.textContent = 'Выбрать версию для macOS'
    help.textContent = 'Откройте меню Apple → «Об этом Mac». Для чипов серии M выберите Apple Silicon, для процессоров Intel — Intel. Требуется macOS 14 или новее.'
    return
  }
  const link = document.querySelector('[data-os="' + os + '"]')
  const name = link.firstElementChild.textContent
  quick.href = link.href
  quick.firstElementChild.textContent = 'Скачать для ' + name
  document.querySelector('#all-platforms').hidden = false
  link.classList.replace('secondary', 'primary')
  const instructions = {
    windows: 'Распакуйте ZIP и откройте GGLauncher.exe. Требуется Microsoft Edge WebView2 Runtime.',
    linux: 'Распакуйте архив и запустите GGLauncher/GGLauncher. На Steam Deck выберите отдельный пакет SteamOS.',
    deck: 'В режиме рабочего стола распакуйте архив и добавьте GGLauncher/SteamDeck.sh в Steam как стороннюю игру.',
    'mac-arm': 'Распакуйте архив и откройте GGLauncher.app. Требуется macOS 14 или новее.',
    'mac-intel': 'Распакуйте архив и откройте GGLauncher.app. Требуется macOS 14 или новее.'
  }
  help.textContent = 'Для вашей системы подходит ' + name + '. ' + instructions[os]
}

recommendDownload()
