"""Check a saved Lite document from the caller’s root. See README for provisioning."""

from pathlib import Path
import re
import stat
import sys


RULES = {"intent": "TSI", "spec": "TSI", "plan": "TSI", "work-block": "TS", "report": "TR"}
MESSAGES = {
    "T1": "Нет H1. Добавьте главный заголовок.",
    "T2": "Пустой H1. Укажите название документа.",
    "T3": "Повторный H1. Проверьте уровень заголовка.",
    "S1": "Нет разделов. Добавьте H2 после H1.",
    "S2": "Пустой H2. Укажите название раздела.",
    "S3": "Нет тела раздела. Добавьте содержимое под H2.",
    "I": "Проверьте ID в имени каталога проекта. Используйте a-z, цифры и одиночные дефисы между группами.",
    "R": "Пустой отчёт. Добавьте содержимое.",
}


def validate_path(kind, raw):
    parts = raw.split("/")
    if any(part in ("", ".", "..") for part in parts) or re.search(
        r"[\x00-\x1f\x7f-\x9f\udc80-\udcff]", raw
    ):
        raise ValueError

    name = parts[-1]
    if kind in ("intent", "spec", "plan"):
        if len(parts) != 4 or parts[:2] != ["docs", "projects"] or name != kind + ".md":
            raise ValueError
        return parts[2]

    if len(parts) < 4 or parts[:2] != ["docs", "changes"]:
        raise ValueError
    if kind == "work-block":
        if len(parts) != 4 or name != "work-block.md":
            raise ValueError
    elif not name.endswith(".md") or name == ".md":
        raise ValueError
    return None


def read_document(path):
    # Stable local tree. Check each parent before looking up its children.
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(parent.lstat().st_mode):
            raise OSError
    if not stat.S_ISREG(path.lstat().st_mode):
        raise OSError
    return path.read_text(encoding="utf-8")


def findings(tokens, rules, project_id, source):
    if project_id is not None and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", project_id):
        yield 1, "I"
    if "R" in rules and not source.strip():
        yield 1, "R"

    headings = [t for t in tokens if t.level == 0 and t.type == "heading_open"]
    first = next((t for t in headings if t.tag == "h1"), None)
    if "S" in rules and first is None:
        yield 1, "T1"

    has_section = False
    pending = None  # Line of an H2 still waiting for a body.
    for index, token in enumerate(tokens):
        if token.level or token.nesting < 0:
            continue
        if token.type != "heading_open":
            if token.type not in ("hr", "html_block"):
                pending = None
            continue
        if token.tag not in ("h1", "h2"):
            continue
        if pending is not None:
            yield pending, "S3"
            pending = None

        line = token.map[0] + 1
        empty = not tokens[index + 1].content.strip()
        if token.tag == "h1":
            if empty:
                yield line, "T2"
            if token is not first:
                yield line, "T3"
        elif "S" in rules and (first is None or token.map[0] > first.map[0]):
            has_section = True
            pending = line
            if empty:
                yield line, "S2"

    if pending is not None:
        yield pending, "S3"
    if "S" in rules and not has_section:
        yield 1, "S1"


def error(message):
    print(message, file=sys.stderr)
    return 2


def main(args):
    if len(args) != 2 or args[0] not in RULES:
        return error("Укажите тип (intent, spec, plan, work-block, report) и относительный путь.")
    kind, raw = args
    try:
        project_id = validate_path(kind, raw)
    except ValueError:
        return error("Путь не соответствует типу документа.")
    try:
        source = read_document(Path(raw))
    except UnicodeDecodeError:
        return error("Документ должен быть в UTF-8.")
    except OSError:
        return error("Проверьте доступность обычного файла и отсутствие символических ссылок.")

    try:
        import markdown_it
        import mdurl

        if (markdown_it.__version__, mdurl.__version__) != ("4.4.0", "0.1.2"):
            return error("Нужны markdown-it-py 4.4.0 и mdurl 0.1.2.")
    except Exception:
        return error("Проверьте установку markdown-it-py и mdurl.")

    rules = RULES[kind]
    try:
        tokens = markdown_it.MarkdownIt("commonmark").parse(source)
        issues = sorted(findings(tokens, rules, project_id, source))
    except Exception:
        return error("Не удалось разобрать Markdown.")
    print(f"{kind} {raw} source=worktree rules={','.join(rules)} findings={len(issues)}")
    for line, code in issues:
        print(f"{raw}:{line}:1: {code} {MESSAGES[code]}")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
