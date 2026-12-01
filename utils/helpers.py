import os
import sys
import json
import locale

def obtener_ruta_recurso(ruta_relativa):
    try:
        base_path = sys._MEIPASS
    except Exception:
        utils_folder = os.path.dirname(os.path.abspath(__file__))
        base_path = os.path.dirname(utils_folder)

    return os.path.join(base_path, ruta_relativa)

def cargar_traducciones():
    lang_code = "en"

    try:
        for env_var in ('LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG'):
            val = os.environ.get(env_var)
            if val:
                lang_code = val.split(':')[0].split('_')[0].split('.')[0].lower()
                break
        
        if lang_code in ("en", "c", "posix"):
            sys_lang = locale.getlocale()[0]
            if sys_lang and sys_lang not in ("C", "POSIX"):
                lang_code = sys_lang[:2].lower()
    except Exception:
        lang_code = "en"

    archivo_sistema = obtener_ruta_recurso(os.path.join("assets", "locales", f"{lang_code}.json"))
    archivo_ingles = obtener_ruta_recurso(os.path.join("assets", "locales", "en.json"))
    ruta_final = archivo_sistema if os.path.exists(archivo_sistema) else archivo_ingles

    try:
        with open(ruta_final, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Could not load translations from {ruta_final}: {e}")
        return {"window_title": "SuperInstall", "welcome_msg": "Welcome"}

def leer_version():
    try:
        with open(obtener_ruta_recurso("VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""
