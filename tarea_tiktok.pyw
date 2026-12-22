"""Lo que corre la tarea de Windows cada hora: una pasada, sin ventana. Ver `python -m agenda tiktok --cada-hora`."""
import sys

from agenda.__main__ import main

sys.argv = ["agenda", "tiktok"]
sys.stdout = sys.stdout or open("nul", "w")  # pythonw no tiene consola donde escribir
main()
