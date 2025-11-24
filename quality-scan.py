import os
import re
import argparse
import statistics

# --- Configuration des arguments ---
parser = argparse.ArgumentParser(description="Analyseur de complexité de projets Java.")
parser.add_argument("path", help="Chemin racine du projet Java")
parser.add_argument("-len", type=int, default=25, help="Seuil de longueur pour warning (défaut: 25)")
parser.add_argument("-crit", type=int, default=200, help="Seuil de longueur critique (défaut: 200)")
parser.add_argument("-tclass", type=int, default=20, help="Nombre de classes à afficher dans le top complexité (défaut: 20)")

args = parser.parse_args()

# --- Structures de données ---
class MethodStat:
    def __init__(self, name, length, return_count, full_class_name):
        self.name = name
        self.length = length
        self.return_count = return_count
        self.full_class_name = full_class_name
        self.complexity = 0  # Nouvel indice de complexité

class ClassStat:
    def __init__(self, name, package):
        self.name = name
        self.package = package
        self.methods = []

    @property
    def full_name(self):
        return f"{self.package}.{self.name}" if self.package else self.name

    def count_over(self, threshold):
        return sum(1 for m in self.methods if m.length > threshold)

# --- Logique de Parsing (Optimisée) ---

def clean_source_code(content):
    """
    Supprime les commentaires (// et /* */) et les string literals
    pour faciliter le parsing des accolades.
    """
    # Regex pour supprimer les commentaires blocs, lignes, et chaines de caractères
    pattern = re.compile(r'//.*?$|/\*.*?\*/|\'(?:\\.|[^\\\'])*\'|"(?:\\.|[^\\"])*"', re.DOTALL | re.MULTILINE)
    
    def replacer(match):
        s = match.group(0)
        if s.startswith('/'): 
            # On remplace par des espaces MAIS on garde les sauts de ligne 
            # pour que les numéros de ligne restent synchronisés avec le fichier original
            return " " + "\n" * s.count('\n')
        return s 
        
    clean_text = re.sub(pattern, replacer, content)
    return clean_text

def scan_java_file(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            raw_lines = f.readlines()
            content = "".join(raw_lines)
    except Exception:
        return None

    # Extraction rapide du package
    package_match = re.search(r'^\s*package\s+([\w\.]+);', content, re.MULTILINE)
    package_name = package_match.group(1) if package_match else ""

    # Extraction du nom de la classe (ou interface/enum)
    class_match = re.search(r'public\s+(class|interface|enum)\s+(\w+)', content)
    if not class_match:
        class_match = re.search(r'(class|interface|enum)\s+(\w+)', content)
    
    class_name = class_match.group(2) if class_match else os.path.basename(filepath).replace('.java', '')
    
    current_class_stat = ClassStat(class_name, package_name)

    # --- Machine à état simplifiée pour trouver les méthodes ---
    
    clean_content = clean_source_code(content)
    lines = clean_content.splitlines()
    
    brace_balance = 0
    in_method = False
    method_start_line = 0
    method_brace_start_level = 0
    current_method_signature = ""

    # Regex pour signature de méthode
    method_sig_pattern = re.compile(r'\s*(public|protected|private|static|\s) +[\w\<\>\[\]]+\s+(\w+) *\([^\)]*\) *(:?throws [\w,\s]+)?\s*\{')
    
    # Regex pour la complexité (mots clés de contrôle + opérateurs logiques)
    # On compte +1 pour chaque occurrence
    complexity_pattern = re.compile(r'\b(if|else|for|while|switch|case|catch|throw)\b|&&|\|\||\?')

    for i, line in enumerate(lines):
        # Sécurité index
        if i >= len(raw_lines):
            break

        stripped = line.strip()
        original_line = raw_lines[i] 
        
        # Compte les return
        returns_in_line = original_line.count("return")

        # Gestion accolades
        open_braces = stripped.count('{')
        close_braces = stripped.count('}')
        
        if not in_method:
            if brace_balance >= 1: 
                match = method_sig_pattern.search(line)
                if match and '{' in line:
                    in_method = True
                    current_method_signature = f"{match.group(2)}()"
                    method_start_line = i
                    method_brace_start_level = brace_balance
                    
                    current_class_stat.methods.append(MethodStat(
                        current_method_signature, 
                        0, 
                        0,
                        current_class_stat.full_name
                    ))
        
        brace_balance += (open_braces - close_braces)

        if in_method:
            current_method = current_class_stat.methods[-1]
            current_method.return_count += returns_in_line
            
            # Calcul de complexité sur la ligne nettoyée (pour ignorer ce qui est en commentaire)
            # On utilise 'line' qui provient de clean_content
            cplx_hits = len(complexity_pattern.findall(line))
            current_method.complexity += cplx_hits
            
            if brace_balance <= method_brace_start_level:
                in_method = False
                end_line = i
                length = end_line - method_start_line + 1
                current_method.length = length

    return current_class_stat

# --- Main Loop ---

print(f"\n-- Analyse du projet: {os.path.basename(os.path.normpath(args.path))}")

global_classes = []
global_functions = []

for root, dirs, files in os.walk(args.path):
    # Ignore les dossiers cachés ou de build standard
    dirs[:] = [d for d in dirs if d not in ['.git', 'target', 'build', 'bin', 'idea', 'vscode']]
    
    for file in files:
        if file.endswith(".java"):
            full_path = os.path.join(root, file)
            stats = scan_java_file(full_path)
            
            if stats:
                global_classes.append(stats)
                for m in stats.methods:
                    global_functions.append(m)

print("-- Fin de l'analyse\n")

# --- Calculs Statistiques ---

total_classes = len(global_classes)
total_functions = len(global_functions)
avg_fct_per_class = round(total_functions / total_classes, 1) if total_classes > 0 else 0
fct_gt_len = sum(1 for f in global_functions if f.length > args.len)
fct_gt_crit = sum(1 for f in global_functions if f.length > args.crit)

print(f"Nombre de classes trouvées: {total_classes}")
print(f"Nombre de fonctions au total: {total_functions}")
print(f"Nombre de fonctions moyen par classe: {avg_fct_per_class}")
print(f"Nombre de fonctions avec une longueur supérieur a {args.len} lignes: {fct_gt_len}")
print(f"Nombre de fonctions avec une longueur supérieur a {args.crit} lignes: {fct_gt_crit}")

# --- Top Classes les plus complexes ---
sorted_classes = sorted(global_classes, 
                        key=lambda c: (c.count_over(args.crit), c.count_over(args.len)), 
                        reverse=True)[:args.tclass]

print(f"\n=== Top {len(sorted_classes)} des classes les plus complexes\n")
print(f" {'ALL':<4} | {'Crt':<4} | {'>'+str(args.len):<4} | Classe")
print("-" * 60)

for c in sorted_classes:
    crit_count = c.count_over(args.crit)
    len_count = c.count_over(args.len)
    total_count = len(c.methods)
    print(f" {total_count:<4} | {crit_count:<4} | {len_count:<4} | {c.name}")

# --- Les fonctions les plus critiques ---
critical_functions = [f for f in global_functions if f.length > args.crit]
# Tri par complexité d'abord, puis longueur
sorted_critical = sorted(critical_functions, key=lambda f: (f.length), reverse=True)

print(f"\n=== Les fonctions les plus critiques\n")
# Ajout de la colonne Cplx
print(f" {'Len':<5} | {'Cplx':<5} | Classe.fct_name()")
print("-" * 65)

if not sorted_critical:
    print("Aucune fonction critique trouvée.")
else:
    for f in sorted_critical:
        short_class = f.full_class_name.split('.')[-1] if '.' in f.full_class_name else f.full_class_name
        name_display = f"{short_class}.{f.name}"
        # Affichage de la complexité
        print(f" {f.length:<5} | {f.complexity:<5} | {name_display}")

print("")