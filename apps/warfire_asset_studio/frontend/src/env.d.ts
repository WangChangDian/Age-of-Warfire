/// <reference types="vite/client" />

declare global {
  interface Window {
    __WARFIRE_WAS_CONNECTION__?: { url: string; token: string } | string
    __TAURI_INTERNALS__?: unknown
    __TAURI__?: unknown
  }
}

export {}
