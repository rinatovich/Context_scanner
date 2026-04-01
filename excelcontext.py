"""
Excel Context Extractor — ENHANCED VERSION
==========================================
Извлекает максимум информации из .xlsx файла в текстовый файл.

Что собирает:
  - Метаданные файла (автор, даты, версия)
  - Все листы (включая скрытые)
  - Именованные диапазоны
  - Для каждого листа:
      - Размеры, видимость, защита
      - Объединённые ячейки
      - Скрытые строки и столбцы
      - Значения И формулы каждой ячейки
      - Форматирование (жирный, курсив, цвет шрифта, цвет фона)
      - Комментарии/заметки
      - Гиперссылки
      - Типы данных
      - Диаграммы (названия, типы)
      - Сводные таблицы
      - Условное форматирование
  - Полная числовая статистика (min, max, mean, median, std, пустые)
  - Обнаружение реальной строки-заголовка

Зависимости: openpyxl, pandas, numpy
Установка:   pip install openpyxl pandas numpy
"""

import os
import sys
from datetime import datetime
from collections import defaultdict

import numpy as np
import pandas as pd
import openpyxl
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, column_index_from_string

# ===================== НАСТРОЙКИ =====================
EXCEL_FILE  = "PROJECT STEPS v1.0.xlsx"   # путь к файлу
OUTPUT_FILE = "context.txt"          # куда писать

MAX_ROWS_PER_SHEET  = 2000   # 0 = без ограничения
MAX_COLS_PER_SHEET  = 0      # 0 = без ограничения
MAX_CELL_LENGTH     = 500    # макс символов одной ячейки
SHOW_EMPTY_CELLS    = False  # показывать пустые ячейки
SHOW_FORMATTING     = True   # форматирование ячеек
SHOW_FORMULAS       = True   # формулы
SHOW_COMMENTS       = True   # комментарии
SHOW_HYPERLINKS     = True   # гиперссылки
SHOW_MERGED_CELLS   = True   # объединённые ячейки
SHOW_HIDDEN         = True   # скрытые строки/столбцы
SHOW_CHARTS         = True   # диаграммы
SHOW_PIVOT_TABLES   = True   # сводные таблицы
SHOW_COND_FORMAT    = True   # условное форматирование
SHOW_NAMED_RANGES   = True   # именованные диапазоны
SHOW_STATISTICS     = True   # числовая статистика
# =====================================================


def sep(char="=", width=70):
    return char * width


def clean_value(val, max_len=MAX_CELL_LENGTH):
    if val is None:
        return ""
    s = str(val).strip().replace("\n", " ").replace("\r", "")
    if len(s) > max_len:
        s = s[:max_len] + f"…[обрезано, всего {len(str(val))} симв.]"
    return s


def color_str(color_obj):
    """Преобразует цвет openpyxl → hex-строку."""
    if color_obj is None:
        return None
    try:
        if color_obj.type == "rgb":
            rgb = color_obj.rgb
            if rgb and rgb != "00000000":
                return f"#{rgb[2:]}"          # убираем alpha-канал
        elif color_obj.type == "theme":
            return f"theme:{color_obj.theme}"
    except Exception:
        pass
    return None


def fmt_cell_info(cell):
    """Форматирование одной ячейки → строка."""
    parts = []
    try:
        f = cell.font
        if f:
            if f.bold:   parts.append("bold")
            if f.italic: parts.append("italic")
            fc = color_str(f.color)
            if fc:       parts.append(f"font:{fc}")
        fill = cell.fill
        if fill and fill.fill_type not in (None, "none"):
            bg = color_str(fill.fgColor)
            if bg:       parts.append(f"bg:{bg}")
        if cell.number_format and cell.number_format not in ("General", "@"):
            parts.append(f"fmt:{cell.number_format}")
    except Exception:
        pass
    return ",".join(parts) if parts else ""


def find_header_row(ws, max_scan=20):
    """Эвристика: ищем строку с максимальным числом непустых ячеек."""
    best_row, best_count = 1, 0
    for row_idx in range(1, min(max_scan + 1, ws.max_row + 1)):
        count = sum(
            1 for cell in ws[row_idx]
            if cell.value is not None and str(cell.value).strip()
        )
        if count > best_count:
            best_count = count
            best_row   = row_idx
    return best_row


def get_hidden_rows(ws):
    hidden = []
    for rd in ws.row_dimensions.values():
        if rd.hidden:
            hidden.append(rd.index)
    return sorted(hidden)


def get_hidden_cols(ws):
    hidden = []
    for letter, cd in ws.column_dimensions.items():
        if cd.hidden:
            hidden.append(letter)
    return sorted(hidden)


def analyze_sheet_data(ws):
    """
    Проходим по всем ячейкам листа и собираем:
    values, formulas, formatting, comments, hyperlinks.
    Возвращает строки для вывода + числовые серии для статистики.
    """
    lines = []

    max_row = ws.max_row or 0
    max_col = ws.max_column or 0

    row_limit = MAX_ROWS_PER_SHEET if MAX_ROWS_PER_SHEET > 0 else max_row
    col_limit = MAX_COLS_PER_SHEET if MAX_COLS_PER_SHEET > 0 else max_col

    header_row_idx = find_header_row(ws)
    lines.append(f"  Предполагаемая строка заголовков: {header_row_idx}")

    # Собираем заголовки
    headers = {}
    for cell in ws[header_row_idx]:
        if cell.value is not None:
            headers[cell.column] = str(cell.value).strip()

    # Числовые данные для статистики: col_idx -> list of floats
    numeric_data = defaultdict(list)

    lines.append(f"\n--- ДАННЫЕ ЛИСТА (строки 1..{min(max_row, row_limit)}, "
                 f"столбцы 1..{min(max_col, col_limit)}) ---\n")

    for row in ws.iter_rows(min_row=1, max_row=min(max_row, row_limit),
                            min_col=1, max_col=min(max_col, col_limit)):
        row_parts = []
        row_idx = row[0].row

        for cell in row:
            val = cell.value
            col_idx = cell.column
            col_letter = get_column_letter(col_idx)
            col_name = headers.get(col_idx, col_letter)
            cell_ref = f"{col_letter}{row_idx}"

            # Пустые — пропускаем если не нужны
            if val is None and not SHOW_EMPTY_CELLS:
                continue

            val_str = clean_value(val)

            # Числовая статистика
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                numeric_data[col_idx].append(val)

            parts = [f"[{cell_ref}]"]

            # Значение
            if val is not None:
                parts.append(f"={val_str}")
            else:
                parts.append("=(пусто)")

            # Тип данных
            data_type = type(val).__name__ if val is not None else "NoneType"
            parts.append(f"тип:{data_type}")

            # Формула
            if SHOW_FORMULAS:
                try:
                    # openpyxl хранит формулу в cell.value если файл открыт без data_only
                    if isinstance(val, str) and val.startswith("="):
                        parts.append(f"ФОРМУЛА:{val}")
                except Exception:
                    pass

            # Форматирование
            if SHOW_FORMATTING:
                fmt = fmt_cell_info(cell)
                if fmt:
                    parts.append(f"[{fmt}]")

            # Комментарий
            if SHOW_COMMENTS and cell.comment:
                txt = clean_value(cell.comment.text)
                author = cell.comment.author or ""
                parts.append(f"💬{author}:{txt}")

            # Гиперссылка
            if SHOW_HYPERLINKS and cell.hyperlink:
                parts.append(f"🔗{cell.hyperlink.target or cell.hyperlink.location}")

            row_parts.append(" ".join(parts))

        if row_parts:
            lines.append(f"  Строка {row_idx}: " + " | ".join(row_parts))

    return lines, numeric_data


def compute_statistics(numeric_data, ws, header_row_idx):
    """Вычисляем числовую статистику по каждому столбцу."""
    lines = ["\n--- ЧИСЛОВАЯ СТАТИСТИКА ПО СТОЛБЦАМ ---\n"]

    # Собираем заголовки
    headers = {}
    for cell in ws[header_row_idx]:
        if cell.value is not None:
            headers[cell.column] = str(cell.value).strip()

    for col_idx in sorted(numeric_data.keys()):
        vals = numeric_data[col_idx]
        if not vals:
            continue
        arr = np.array(vals, dtype=float)
        col_letter = get_column_letter(col_idx)
        col_name = headers.get(col_idx, col_letter)

        non_nan = arr[~np.isnan(arr)]
        if len(non_nan) == 0:
            continue

        lines.append(
            f"  {col_letter} ({col_name}):\n"
            f"    Значений: {len(non_nan)}  |  "
            f"Пустых/NaN: {len(arr) - len(non_nan)}\n"
            f"    Min:    {non_nan.min():,.4f}\n"
            f"    Max:    {non_nan.max():,.4f}\n"
            f"    Сумма:  {non_nan.sum():,.4f}\n"
            f"    Среднее:{np.mean(non_nan):,.4f}\n"
            f"    Медиана:{np.median(non_nan):,.4f}\n"
            f"    Ст.откл:{np.std(non_nan):,.4f}\n"
            f"    Уник.значений: {len(set(non_nan))}\n"
        )

    return lines


def get_charts_info(ws):
    lines = []
    try:
        charts = ws._charts
        if not charts:
            return lines
        lines.append(f"\n--- ДИАГРАММЫ ({len(charts)} шт.) ---\n")
        for i, chart in enumerate(charts, 1):
            chart_type = type(chart).__name__
            title = ""
            try:
                title = chart.title or ""
            except Exception:
                pass
            lines.append(f"  Диаграмма {i}: тип={chart_type}, заголовок={title}")
    except Exception:
        pass
    return lines


def get_pivot_tables_info(ws):
    lines = []
    try:
        pivots = ws._pivots
        if not pivots:
            return lines
        lines.append(f"\n--- СВОДНЫЕ ТАБЛИЦЫ ({len(pivots)} шт.) ---\n")
        for i, pt in enumerate(pivots, 1):
            lines.append(f"  Сводная {i}: {pt.name or '(без имени)'}, "
                         f"диапазон={pt.location}")
    except Exception:
        pass
    return lines


def get_conditional_formatting(ws):
    lines = []
    try:
        cf = ws.conditional_formatting._cf_rules
        if not cf:
            return lines
        lines.append(f"\n--- УСЛОВНОЕ ФОРМАТИРОВАНИЕ ({len(cf)} правил) ---\n")
        for rng, rules in cf.items():
            for rule in rules:
                rule_type = getattr(rule, "type", "?")
                formula = ""
                try:
                    formula = str(rule.formula) if rule.formula else ""
                except Exception:
                    pass
                lines.append(f"  Диапазон {rng}: тип={rule_type} {formula}")
    except Exception:
        pass
    return lines


def analyze_sheet(wb, sheet_name):
    """Полный анализ одного листа."""
    output = []
    output.append(f"\n{sep()}")
    output.append(f"ЛИСТ: «{sheet_name}»")
    output.append(sep())

    ws_data = wb[sheet_name]       # для данных (data_only=True уже в wb)
    ws_meta = wb[sheet_name]       # тот же объект, formulas тоже здесь

    # Базовая инфа
    state = ws_data.sheet_state
    output.append(f"Видимость: {state}")
    output.append(f"Размер: строк={ws_data.max_row or 0}, столбцов={ws_data.max_column or 0}")

    if ws_data.sheet_properties and ws_data.sheet_properties.tabColor:
        try:
            tc = ws_data.sheet_properties.tabColor
            output.append(f"Цвет вкладки: {tc.rgb or tc.theme}")
        except Exception:
            pass

    # Защита
    if ws_data.protection and ws_data.protection.sheet:
        output.append("Лист защищён паролем!")

    # Объединённые ячейки
    if SHOW_MERGED_CELLS and ws_data.merged_cells.ranges:
        merged = [str(r) for r in ws_data.merged_cells.ranges]
        output.append(f"\nОбъединённые ячейки ({len(merged)} диапазонов):")
        output.append("  " + ", ".join(merged))

    # Скрытые строки / столбцы
    if SHOW_HIDDEN:
        hidden_rows = get_hidden_rows(ws_data)
        hidden_cols = get_hidden_cols(ws_data)
        if hidden_rows:
            output.append(f"\nСкрытые строки: {hidden_rows}")
        if hidden_cols:
            output.append(f"Скрытые столбцы: {hidden_cols}")

    # Диаграммы
    if SHOW_CHARTS:
        output.extend(get_charts_info(ws_data))

    # Сводные таблицы
    if SHOW_PIVOT_TABLES:
        output.extend(get_pivot_tables_info(ws_data))

    # Условное форматирование
    if SHOW_COND_FORMAT:
        output.extend(get_conditional_formatting(ws_data))

    # Данные ячеек
    data_lines, numeric_data = analyze_sheet_data(ws_data)
    output.extend(data_lines)

    # Числовая статистика
    if SHOW_STATISTICS and numeric_data:
        header_row_idx = find_header_row(ws_data)
        output.extend(compute_statistics(numeric_data, ws_data, header_row_idx))

    return "\n".join(str(x) for x in output)


def get_file_metadata(wb):
    """Метаданные книги."""
    lines = [f"{sep()}", "МЕТАДАННЫЕ ФАЙЛА", sep()]
    props = wb.properties
    fields = {
        "Заголовок":       props.title,
        "Тема":            props.subject,
        "Автор":           props.creator,
        "Последний автор": props.lastModifiedBy,
        "Описание":        props.description,
        "Ключевые слова":  props.keywords,
        "Категория":       props.category,
        "Создан":          str(props.created)  if props.created  else "",
        "Изменён":         str(props.modified) if props.modified else "",
        "Версия":          props.version,
        "Язык":            props.language,
    }
    for k, v in fields.items():
        if v:
            lines.append(f"  {k}: {v}")

    # Именованные диапазоны (совместимо с openpyxl 3.0+ и 3.1+)
    if SHOW_NAMED_RANGES:
        try:
            # openpyxl >= 3.1: wb.defined_names — это dict-подобный объект
            dn_obj = wb.defined_names
            if hasattr(dn_obj, "definedName"):
                defined_names = list(dn_obj.definedName)          # старый API
            elif hasattr(dn_obj, "items"):
                defined_names = [v for _, v in dn_obj.items()]    # новый API
            else:
                defined_names = list(dn_obj)                      # fallback
            if defined_names:
                lines.append(f"\nИменованные диапазоны ({len(defined_names)} шт.):")
                for dn in defined_names:
                    name  = getattr(dn, "name",      "?")
                    value = getattr(dn, "attr_text", None) or getattr(dn, "value", "?")
                    lines.append(f"  {name}  =  {value}")
        except Exception as e:
            lines.append(f"\nИменованные диапазоны: (не удалось прочитать: {e})")

    return "\n".join(lines)


def main():
    if not os.path.exists(EXCEL_FILE):
        print(f"❌  Файл не найден: {EXCEL_FILE}")
        sys.exit(1)

    print(f"📂  Открываем: {EXCEL_FILE}")
    start_time = datetime.now()

    # Загружаем книгу дважды — с values и с формулами
    print("   → читаем значения ячеек (data_only=True)…")
    wb = load_workbook(EXCEL_FILE, data_only=True, read_only=False)

    sheet_names = wb.sheetnames
    print(f"   → листов найдено: {len(sheet_names)}")

    full_output = []
    full_output.append("╔" + "═" * 68 + "╗")
    full_output.append("║       EXCEL CONTEXT — ПОЛНЫЙ ЭКСПОРТ                         ║")
    full_output.append("╚" + "═" * 68 + "╝")
    full_output.append(f"Файл:     {os.path.abspath(EXCEL_FILE)}")
    full_output.append(f"Экспорт:  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    full_output.append(f"Листов:   {len(sheet_names)}")
    full_output.append(f"Листы:    {', '.join(sheet_names)}")
    full_output.append("")

    # Метаданные
    full_output.append(get_file_metadata(wb))
    full_output.append("")

    # Анализ каждого листа
    for sheet in sheet_names:
        print(f"   → анализируем лист: «{sheet}»")
        try:
            sheet_output = analyze_sheet(wb, sheet)
            full_output.append(sheet_output)
        except Exception as e:
            full_output.append(f"\n[ОШИБКА при обработке листа «{sheet}»: {e}]")

    wb.close()

    # Второй проход — формулы (data_only=False)
    if SHOW_FORMULAS:
        print("   → читаем формулы (data_only=False)…")
        full_output.append(f"\n{sep()}")
        full_output.append("ФОРМУЛЫ (второй проход, data_only=False)")
        full_output.append(sep())
        try:
            wb2 = load_workbook(EXCEL_FILE, data_only=False, read_only=True)
            for sheet in wb2.sheetnames:
                ws2 = wb2[sheet]
                formula_cells = []
                max_row = ws2.max_row or 0
                max_col = ws2.max_column or 0
                row_limit = MAX_ROWS_PER_SHEET if MAX_ROWS_PER_SHEET > 0 else max_row
                col_limit = MAX_COLS_PER_SHEET if MAX_COLS_PER_SHEET > 0 else max_col
                for row in ws2.iter_rows(max_row=min(max_row, row_limit),
                                         max_col=min(max_col, col_limit)):
                    for cell in row:
                        if isinstance(cell.value, str) and cell.value.startswith("="):
                            formula_cells.append(
                                f"    {get_column_letter(cell.column)}{cell.row}: "
                                f"{clean_value(cell.value)}"
                            )
                if formula_cells:
                    full_output.append(f"\n  Лист «{sheet}» — {len(formula_cells)} ячеек с формулами:")
                    full_output.extend(formula_cells)
            wb2.close()
        except Exception as e:
            full_output.append(f"  [Ошибка чтения формул: {e}]")

    # Итог
    elapsed = (datetime.now() - start_time).total_seconds()
    full_output.append(f"\n{sep()}")
    full_output.append(f"Экспорт завершён за {elapsed:.1f} сек.")
    full_output.append(sep())

    # Запись
    content = "\n".join(full_output)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(content)

    size_kb = os.path.getsize(OUTPUT_FILE) / 1024
    print(f"\n✅  Готово! Сохранено в: {OUTPUT_FILE}")
    print(f"   Размер файла: {size_kb:.1f} KB")
    print(f"   Время:        {elapsed:.1f} сек.")


if __name__ == "__main__":
    main()