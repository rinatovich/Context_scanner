import os
import fnmatch
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk, messagebox


# --- КОНФИГУРАЦИЯ СТЕКОВ ---
# Здесь мы определяем, что игнорировать и что включать для каждого стека
TECH_STACKS = {
    "General (Full)": {
        "exclude_dirs": {".git", ".svn", "__pycache__", "node_modules", "venv", ".venv", "env", "dist", "build", ".idea", ".vscode"},
        "include_ext": {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".md", ".env.example", "Dockerfile", ".sh"},
    },
    "Django / Python": {
        "exclude_dirs": {".git", "__pycache__", "venv", ".venv", "env", "static", "media", "staticfiles"},
        "include_ext": {".py", ".html", ".css", ".js", ".sh", "Dockerfile", ".yml", ".yaml"},
        "core_files": {"manage.py", "requirements.txt", "settings.py", "urls.py", "wsgi.py", "asgi.py"}
    },
    "React / Node.js": {
        "exclude_dirs": {".git", "node_modules", "dist", "build", "coverage"},
        "include_ext": {".js", ".jsx", ".ts", ".tsx", ".css", ".scss", ".html", ".json", ".svg"},
        "core_files": {"package.json", "vite.config.ts", "tailwind.config.js", "tsconfig.json", "index.html"}
    }
}

class ProjectScanner:
    def __init__(self):
        self.total_files = 0
        self.excluded_count = 0

    def should_ignore(self, path, exclude_dirs):
        """Проверяет, входит ли путь в список игнорируемых директорий"""
        parts = Path(path).parts
        return any(d in parts for d in exclude_dirs)

    def is_text_file(self, filename, include_ext):
        """Проверяет, подходит ли файл по расширению"""
        ext = Path(filename).suffix.lower()
        return ext in include_ext or Path(filename).name in include_ext

    def build_tree(self, root_path, exclude_dirs, prefix=""):
        """Рекурсивно строит дерево директорий для отчета"""
        tree_str = ""
        try:
            items = sorted(os.listdir(root_path))
        except PermissionError:
            return prefix + " [Access Denied]\n"

        # Фильтруем папки
        items = [i for i in items if i not in exclude_dirs]
        
        for i, item in enumerate(items):
            path = os.path.join(root_path, item)
            is_last = i == len(items) - 1
            connector = "└── " if is_last else "├── "
            
            if os.path.isdir(path):
                tree_str += f"{prefix}{connector}{item}/\n"
                extension = "    " if is_last else "│   "
                tree_str += self.build_tree(path, exclude_dirs, prefix + extension)
            else:
                tree_str += f"{prefix}{connector}{item}\n"
        return tree_str
    
    def read_file_safe(self, file_path):
        """Безопасное чтение текстового файла с поддержкой разных кодировок"""
        # Пропускаем слишком большие файлы (> 500 КБ) для экономии контекста
        if os.path.getsize(file_path) > 500 * 1024:
            return "[Файл слишком велик для включения в контекст]\n"

        for encoding in ['utf-8', 'windows-1251', 'latin-1']:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    return f.read()
            except (UnicodeDecodeError, PermissionError):
                continue
        return "[Ошибка чтения: неподдерживаемая кодировка или нет доступа]\n"

    def collect_context(self, root_dir, stack_name, mode="Detailed"):
        """
        Собирает весь контекст в одну строку.
        mode: "Detailed" (все файлы), "Core Only" (только ключевые файлы), "Structure Only"
        """
        config = TECH_STACKS.get(stack_name, TECH_STACKS["General (Full)"])
        exclude_dirs = config["exclude_dirs"]
        include_ext = config["include_ext"]
        core_files = config.get("core_files", set())

        output = []
        output.append("=" * 80)
        output.append(f"PROJECT CONTEXT: {os.path.basename(root_dir)}")
        output.append(f"Stack: {stack_name} | Mode: {mode}")
        output.append(f"Date: {Path(__file__).stat().st_mtime}") # Примерная метка
        output.append("=" * 80 + "\n")

        # 1. Сначала всегда добавляем дерево проекта
        output.append("### DIRECTORY STRUCTURE")
        output.append(self.build_tree(root_dir, exclude_dirs))
        output.append("\n" + "=" * 40 + "\n")

        if mode == "Structure Only":
            return "".join(output)

        # 2. Обходим файлы и собираем содержимое
        output.append("### FILE CONTENT")
        
        for root, dirs, files in os.walk(root_dir):
            # Фильтруем папки на лету
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            if self.should_ignore(root, exclude_dirs):
                continue

            for file in sorted(files):
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, root_dir)

                # Логика включения в зависимости от режима
                is_core = file in core_files or Path(file).name in core_files
                should_include = False

                if mode == "Detailed":
                    if self.is_text_file(file, include_ext):
                        should_include = True
                elif mode == "Core Only":
                    if is_core:
                        should_include = True
                
                if should_include:
                    output.append(f"\nFILE: {rel_path}")
                    output.append("-" * len(f"FILE: {rel_path}"))
                    output.append(self.read_file_safe(file_path))
                    output.append("\n" + "#" * 30)
                    self.total_files += 1

        output.append(f"\n### END OF CONTEXT (Total files included: {self.total_files})")
        return "".join(output)
    



class ContextApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Prompt Context Builder v1.0")
        self.root.geometry("600x500")
        self.root.configure(bg="#f0f0f0")

        # Переменные
        self.selected_path = tk.StringVar()
        self.selected_stack = tk.StringVar(value="General (Full)")
        self.selected_mode = tk.StringVar(value="Detailed")

        self.setup_ui()

    def setup_ui(self):
        style = ttk.Style()
        style.configure("TFrame", background="#f0f0f0")
        
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Выбор директории ---
        ttk.Label(main_frame, text="1. Путь к проекту:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        path_frame = ttk.Frame(main_frame)
        path_frame.pack(fill=tk.X, pady=(5, 15))
        
        ttk.Entry(path_frame, textvariable=self.selected_path).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(path_frame, text="Обзор", command=self.browse_dir).pack(side=tk.RIGHT)

        # --- Выбор Стека ---
        ttk.Label(main_frame, text="2. Технологический стек:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        stack_combo = ttk.Combobox(main_frame, textvariable=self.selected_stack, values=list(TECH_STACKS.keys()), state="readonly")
        stack_combo.pack(fill=tk.X, pady=(5, 15))

        # --- Режим детализации ---
        ttk.Label(main_frame, text="3. Режим сборки:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        modes = [("Максимально детальный", "Detailed"), 
                 ("Только основные файлы (Core)", "Core Only"), 
                 ("Только структура папок", "Structure Only")]
        
        for text, mode in modes:
            ttk.Radiobutton(main_frame, text=text, variable=self.selected_mode, value=mode).pack(anchor=tk.W, pady=2)

        # --- Лог событий ---
        ttk.Label(main_frame, text="Консоль:", font=("Arial", 9)).pack(anchor=tk.W, pady=(15, 0))
        self.log_area = tk.Text(main_frame, height=8, font=("Consolas", 9), state="disabled", bg="#e8e8e8")
        self.log_area.pack(fill=tk.BOTH, expand=True, pady=5)

        # --- Кнопка запуска ---
        self.btn_run = ttk.Button(main_frame, text="СОБРАТЬ КОНТЕКСТ", command=self.run_process)
        self.btn_run.pack(fill=tk.X, pady=(10, 0))

    def log(self, message):
        self.log_area.config(state="normal")
        self.log_area.insert(tk.END, message + "\n")
        self.log_area.see(tk.END)
        self.log_area.config(state="disabled")
        self.root.update()

    def browse_dir(self):
        path = filedialog.askdirectory()
        if path:
            self.selected_path.set(path)

    def run_process(self):
        root_dir = self.selected_path.get()
        if not root_dir or not os.path.exists(root_dir):
            messagebox.showerror("Ошибка", "Пожалуйста, выберите существующую директорию проекта.")
            return

        stack = self.selected_stack.get()
        mode = self.selected_mode.get()
        
        self.btn_run.config(state="disabled")
        self.log(f"Начинаю сборку...\nСтек: {stack}\nРежим: {mode}")

        try:
            scanner = ProjectScanner()
            context_data = scanner.collect_context(root_dir, stack, mode)
            
            # Сохранение в файл
            save_path = os.path.join(os.path.dirname(root_dir), f"{os.path.basename(root_dir)}_context.txt")
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(context_data)
            
            self.log("-" * 30)
            self.log(f"Успешно! Файл сохранен:\n{save_path}")
            self.log(f"Всего файлов включено: {scanner.total_files}")
            messagebox.showinfo("Готово", f"Контекст собран и сохранен в:\n{save_path}")
        
        except Exception as e:
            self.log(f"Критическая ошибка: {str(e)}")
            messagebox.showerror("Ошибка", f"Произошел сбой: {str(e)}")
        
        finally:
            self.btn_run.config(state="normal")

if __name__ == "__main__":
    root = tk.Tk()
    app = ContextApp(root)
    root.mainloop()