import os
import threading
import time


def _restart_loop(interval_seconds: int):
  time.sleep(interval_seconds)
  print("12 saat doldu, bot yeniden başlatılıyor...")
  # Render'ın servisi sıfırdan ve temiz şekilde yeniden başlatmasını tetikler
  os._exit(1)


def start_auto_restart(hours: int = 12):
  """Belirtilen saat aralığında botu otomatik olarak yeniden başlatır."""
  interval_seconds = hours * 3600
  t = threading.Thread(
      target=_restart_loop, args=(interval_seconds,), daemon=True
  )
  t.start()
  print(f"Otomatik restart aktif: {hours} saatte bir çalışacak.")
