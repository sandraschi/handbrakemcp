// Dev: the backend on 10875. The NSIS build bakes the installed app's operator
// port in via VITE_API_BASE (native/build.ps1), so the two never collide.
export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:10875";
