README - Instalación y Configuración del Proyecto
==================================================================

# Paso 1 - Instalar Python 64-bit y preparar el entorno del proyecto (Windows Server 2022)

1) Instalar la última versión de Python desde https://www.python.org/downloads/

2) Crear la carpeta del proyecto y un entorno virtual:
   mkdir C:\WebApps\tienda_sql
   cd C:\WebApps\tienda_sql
   python -m venv .venv

3) Habilitar la ejecución de scripts y activar el entorno virtual de Python:
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force
   .\.venv\Scripts\Activate.ps1

# Paso 2 - Preparar Visual Studio Code y conectar con Oracle

1) Instalar Visual Studio Code desde: https://code.visualstudio.com 
   - (Durante la instalación, marcar la opción **“Add to PATH”**)

2) Abrir la carpeta del proyecto en VS Code:
   - Iniciar VS Code.
   - Menú → File > Open Folder → seleccionar C:\WebApps\tienda_sql.

3) Instalar extensiones necesarias en VS Code:
   - Python (Microsoft)
   - Pylance
   - Oracle Developer Tools for VS Code

4) Instalar el cliente de Oracle y Flask en el entorno virtual:
   pip install oracledb flask
   
# Paso 3 - Aplicación con flask

1) Archivos del proyecto
   - Copiar el archivo app_ui.py en C:\WebApps\tienda_sql\
   - Copiar la carpeta llamada \templates a C:\WebApps\tienda_sql\
   
 2) Ejecutar el proyecto
      - Correr el archivo app_ui.py desde el venv creado anteriormente en Visual Studio Code (https://code.visualstudio.com/docs/python/environments)
      - Abrir el servidor web por medio de un navegador web: http://localhost/5001/ui
   
   
	
