/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend base URL baked in by native/build.ps1 for the installed app. */
  readonly VITE_API_BASE?: string;
}
