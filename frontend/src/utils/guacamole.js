let scriptPromise = null

export function loadGuacamole() {
  if (window.Guacamole) return Promise.resolve(window.Guacamole)
  if (scriptPromise) return scriptPromise
  scriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = '/vendor/guacamole/1.6.0/all.min.js'
    script.async = true
    script.onload = () => (window.Guacamole ? resolve(window.Guacamole) : reject(new Error('Guacamole 客户端加载失败')))
    script.onerror = () => reject(new Error('Guacamole 客户端加载失败'))
    document.head.appendChild(script)
  })
  return scriptPromise
}
