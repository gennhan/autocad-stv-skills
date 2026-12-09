# -*- coding: utf-8 -*-
"""Tham số và biểu thức trong spec (khối `params`): trường số có thể ghi "=L-2*a".

Chỉ cho phép: số, tên tham số, + − × ÷ ** %, ngoặc, hàm min max abs round sqrt, sin cos tan (đối số theo ĐỘ),
asin acos atan atan2 (trả độ), hằng pi. Không dùng eval: duyệt cây ast. Cùng bộ biểu thức được dịch sang AutoLISP
(to_lisp) để spec_to_lisp giữ tính tham số."""
import ast
import math
import operator
import re

BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.Mod: operator.mod}
UN = {ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCS = {"min": min, "max": max, "abs": abs, "round": round, "sqrt": math.sqrt,
         "sin": lambda d: math.sin(math.radians(d)), "cos": lambda d: math.cos(math.radians(d)),
         "tan": lambda d: math.tan(math.radians(d)), "asin": lambda v: math.degrees(math.asin(v)),
         "acos": lambda v: math.degrees(math.acos(v)), "atan": lambda v: math.degrees(math.atan(v)),
         "atan2": lambda y, x: math.degrees(math.atan2(y, x))}
CONST = {"pi": math.pi}


class BieuThucLoi(ValueError):
    pass


def is_expr(v):
    return isinstance(v, str) and v.startswith("=")


def _parse(expr):
    src = expr[1:] if expr.startswith("=") else expr          # số thập phân dùng dấu chấm (dấu phẩy là phân cách đối số)
    try:
        return ast.parse(src, mode="eval").body
    except SyntaxError as exc:
        raise BieuThucLoi(f"biểu thức sai cú pháp: {expr!r}") from exc


def evaluate(expr, params):
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id in params:
                return float(params[n.id])
            if n.id in CONST:
                return CONST[n.id]
            raise BieuThucLoi(f"tham số chưa khai báo: {n.id!r} trong {expr!r}")
        if isinstance(n, ast.BinOp) and type(n.op) in BIN:
            return BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in UN:
            return UN[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            return float(FUNCS[n.func.id](*[ev(a) for a in n.args]))
        raise BieuThucLoi(f"thành phần không được phép trong {expr!r}: {ast.dump(n)[:40]}")
    try:
        return ev(_parse(expr))
    except ZeroDivisionError as exc:
        raise BieuThucLoi(f"chia cho 0 trong {expr!r}") from exc


def resolve_params(params, overrides=None):
    """Tham số có thể tham chiếu nhau ("B": "=L/2"). Trả {tên: số}."""
    raw = dict(params or {})
    raw.update(overrides or {})
    out, todo = {}, dict(raw)
    for _ in range(len(todo) + 1):
        progressed = False
        for k, v in list(todo.items()):
            try:
                out[k] = evaluate(v, out) if is_expr(v) else float(v)
            except BieuThucLoi as exc:
                if "chưa khai báo" in str(exc):
                    continue
                raise
            del todo[k]
            progressed = True
        if not todo:
            return out
        if not progressed:
            break
    raise BieuThucLoi(f"tham số vòng tròn hoặc thiếu: {sorted(todo)}")


def substitute(obj, params, path="", errors=None):
    """Thay mọi chuỗi "=…" trong obj (dict/list lồng) bằng số. Trả (obj mới, [lỗi])."""
    errors = [] if errors is None else errors
    if is_expr(obj):
        try:
            return evaluate(obj, params), errors
        except BieuThucLoi as exc:
            errors.append(f"{path}: {exc}")
            return obj, errors
    if isinstance(obj, str) and "{" in obj and params:
        # chữ có tham số: "4 lỗ Ø{d}" → "4 lỗ Ø11" (chỉ tên tham số đã khai; mã định dạng MTEXT {\…} không đụng tới)
        return NAME_REF.sub(lambda m: fmt(params[m.group(1)]) if m.group(1) in params else m.group(0), obj), errors
    if isinstance(obj, dict):
        return {k: substitute(v, params, f"{path}.{k}" if path else k, errors)[0] for k, v in obj.items()}, errors
    if isinstance(obj, list):
        return [substitute(v, params, f"{path}[{i}]", errors)[0] for i, v in enumerate(obj)], errors
    return obj, errors


NAME_REF = re.compile(r"\{([A-Za-z_]\w*)\}")


def fmt(v):
    """Số trong chữ bản vẽ: bỏ số 0 thừa, dấu phẩy thập phân (TCVN)."""
    s = f"{round(float(v), 4):.4f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


# ---------------------------------------------------------------- AutoLISP

LISP_FUNCS = {"sqrt": "sqrt", "abs": "abs", "min": "min", "max": "max"}


def lisp_name(name):
    """Tên biến LISP của tham số. AutoLISP không phân biệt hoa thường nên 'D' và 'd' phải khác tên:
    chữ hoa X → '_x', thêm tiền tố 'p:' (D → p:_d, d → p:d, L → p:_l)."""
    return "p:" + "".join("_" + c.lower() if c.isupper() else c for c in name)


def to_lisp(v, params=()):
    """Số → '160.0'; biểu thức "=L-2*a" → '(- p:_l (* 2.0 p:a))' (tên tham số qua lisp_name)."""
    if not is_expr(v):
        return _num(float(v))

    def tl(n):
        if isinstance(n, ast.Constant):
            return _num(float(n.value))
        if isinstance(n, ast.Name):
            if n.id == "pi":
                return "pi"
            return lisp_name(n.id)
        if isinstance(n, ast.BinOp):
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "expt", ast.Mod: "rem"}[type(n.op)]
            return f"({op} {tl(n.left)} {tl(n.right)})"
        if isinstance(n, ast.UnaryOp):
            return f"(- {tl(n.operand)})" if isinstance(n.op, ast.USub) else tl(n.operand)
        if isinstance(n, ast.Call):
            f, args = n.func.id, [tl(a) for a in n.args]
            if f in ("sin", "cos"):
                return f"({f} (* {args[0]} (/ pi 180.0)))"
            if f == "tan":
                return f"(stv:tan (* {args[0]} (/ pi 180.0)))"
            if f in ("asin", "acos", "atan"):
                return f"(* (stv:{f} {args[0]}) (/ 180.0 pi))"
            if f == "atan2":
                return f"(* (atan {args[0]} {args[1]}) (/ 180.0 pi))"
            if f == "round":
                return f"(fix (+ {args[0]} 0.5))"
            return f"({LISP_FUNCS[f]} {' '.join(args)})"
        raise BieuThucLoi(f"không dịch được sang LISP: {ast.dump(n)[:40]}")
    return tl(_parse(v))


def _num(x):
    s = repr(float(x))
    return s if "e" not in s else f"{x:.12f}"
