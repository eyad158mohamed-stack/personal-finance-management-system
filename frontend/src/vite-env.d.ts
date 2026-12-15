/// <reference types="vite/client" />
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_SUPPORTED_CURRENCIES?: string;
  readonly VITE_RESET_EMAIL_DISABLED?: string;
}
interface ImportMeta {
  readonly env: ImportMetaEnv;
}
