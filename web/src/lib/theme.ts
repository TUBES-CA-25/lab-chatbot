import { useEffect, useState } from "preact/hooks";

/**
 * Ikuti mode siang/malam website ICLabs.
 *
 * Satu-satunya sumber kebenaran adalah kelas "night-mode" di <html>/<body>, karena
 * website ICLabs sendiri yang menentukan tema (dari localStorage "theme", cookie, atau
 * jam server). Widget TIDAK membaca localStorage / preferensi OS sendiri, agar tidak
 * pernah tampil gelap saat website sedang siang (atau sebaliknya).
 *
 * Halaman penuh /chatbot/ menyetel kelas yang sama saat dimuat (lihat vite.config.ts).
 */
function isNight(): boolean {
  return (
    document.documentElement.classList.contains("night-mode") ||
    Boolean(document.body?.classList.contains("night-mode"))
  );
}

export function useIclabsNight(): boolean {
  const [night, setNight] = useState(isNight);

  useEffect(() => {
    const update = () => setNight(isNight());
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    if (document.body) observer.observe(document.body, { attributes: true, attributeFilter: ["class"] });
    update();
    return () => observer.disconnect();
  }, []);

  return night;
}
