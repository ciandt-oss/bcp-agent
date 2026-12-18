"""
Formula Evaluator for BCP Pipelines.

Evaluates scoreFormula strings from pipeline cell and total definitions against
JSON outputs and upstream cell bindings using a restricted AST evaluator.
"""

import ast
import logging
import math
import re
from typing import Any, Dict, Match, Optional, Tuple, Union

_IDENTIFIER_PATTERN = re.compile(r"(?<![a-zA-Z0-9_.])([a-zA-Z_][a-zA-Z0-9_.]*)(?![a-zA-Z0-9_.(])")
_COUNT_PATTERN = re.compile(r"(?<![a-zA-Z0-9_])count\(([^()]+)\)")
_SUM_PATTERN = re.compile(r"(?<![a-zA-Z0-9_])sum\(([^()]+)\)")
_CEIL_PATTERN = re.compile(r"(?<![a-zA-Z0-9_])ceil\(")
_BUILTINS = frozenset({"_ceil"})


class FormulaEvaluator:
    """Safely evaluates scoreFormula expressions against cell output and bindings."""

    def __init__(self, logger: Optional[logging.Logger] = None) -> None:
        self.logger = logger or logging.getLogger(__name__)

    def evaluate(
        self,
        formula: str,
        output: Dict[str, Any],
        bindings: Optional[Dict[str, Any]] = None,
    ) -> float:
        """
        Evaluate a scoreFormula and return the numeric score.

        Args:
            formula: The formula string (e.g. "sum(scores_extracted)")
            output: The parsed JSON output dict from the LLM cell
            bindings: Optional dict of binding values from upstream cells

        Returns:
            The evaluated score as an int or float

        Raises:
            ValueError: If the formula cannot be evaluated
        """
        if not formula or not formula.strip():
            raise ValueError("Empty formula")

        resolved_bindings = bindings or {}

        try:
            transformed = self._transform_formula(formula, output, resolved_bindings)
            result = self._safe_eval(transformed)
            score: Union[int, float] = (
                int(result) if isinstance(result, float) and result.is_integer() else result
            )
            self.logger.debug(f"Formula '{formula}' -> '{transformed}' -> {score}")
            return score
        except Exception as exc:
            self.logger.error(
                f"Failed to evaluate formula '{formula}': {exc}. "
                f"Output keys: {list(output.keys())}, Bindings: {list(resolved_bindings.keys())}"
            )
            raise ValueError(f"Formula evaluation failed: {formula}") from exc

    def _transform_formula(
        self,
        formula: str,
        output: Dict[str, Any],
        bindings: Dict[str, Any],
    ) -> str:
        """Transform a formula into a pure arithmetic Python expression."""
        result = self._replace_count(formula, output)
        result = self._replace_sum(result, output)
        result = _CEIL_PATTERN.sub("_ceil(", result)
        result = self._replace_field_refs(result, output, bindings)
        return result

    @staticmethod
    def _coerce_numeric(ident: str, value: Any) -> Union[int, float]:
        """Coerce a resolved field value to a finite int or float, rejecting booleans."""
        if isinstance(value, bool):
            raise ValueError(f"Boolean value is not valid for numeric identifier '{ident}'")
        if value is None:
            return 0
        if isinstance(value, (int, float)):
            if not math.isfinite(value):
                raise ValueError(f"Non-finite numeric value for identifier '{ident}': {value}")
            return value
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError(f"Empty string value for numeric identifier '{ident}'")
            try:
                parsed = float(stripped)
            except ValueError as exc:
                raise ValueError(
                    f"Non-numeric string value for identifier '{ident}': {value!r}"
                ) from exc
            if not math.isfinite(parsed):
                raise ValueError(f"Non-finite numeric value for identifier '{ident}': {value!r}")
            return int(parsed) if parsed.is_integer() else parsed
        raise ValueError(
            f"Unsupported value type for numeric identifier '{ident}': {type(value).__name__}"
        )

    @staticmethod
    def _resolve_identifier(
        ident: str,
        output: Dict[str, Any],
        bindings: Dict[str, Any],
    ) -> Tuple[bool, Any]:
        """Look up a flat or dotted identifier in bindings first, then output."""
        if ident in bindings:
            return True, bindings[ident]
        if ident in output:
            return True, output[ident]

        if "." in ident:
            parts = ident.split(".")
            for source in (bindings, output):
                current: Any = source
                found = True
                for part in parts:
                    if isinstance(current, dict) and part in current:
                        current = current[part]
                    else:
                        found = False
                        break
                if found:
                    return True, current

        return False, None

    @staticmethod
    def _replace_count(formula: str, output: Dict[str, Any]) -> str:
        """Replace count(field_name) with the length of the array at output[field_name]."""

        def replacer(match: Match[str]) -> str:
            field = match.group(1).strip()
            arr = output.get(field)
            if arr is None:
                return "0"
            if isinstance(arr, list):
                return str(len(arr))
            return str(FormulaEvaluator._coerce_numeric(field, arr))

        return _COUNT_PATTERN.sub(replacer, formula)

    @staticmethod
    def _replace_sum(formula: str, output: Dict[str, Any]) -> str:
        """Replace sum(field_name) with the numeric sum of output[field_name]."""

        def replacer(match: Match[str]) -> str:
            field = match.group(1).strip()
            arr = output.get(field)
            if arr is None:
                return "0"
            if isinstance(arr, list):
                values = [FormulaEvaluator._coerce_numeric(field, item) for item in arr]
                total: Union[int, float] = sum(values)
                return str(total)
            return str(FormulaEvaluator._coerce_numeric(field, arr))

        return _SUM_PATTERN.sub(replacer, formula)

    @staticmethod
    def _replace_field_refs(
        formula: str,
        output: Dict[str, Any],
        bindings: Dict[str, Any],
    ) -> str:
        """Replace bare and dotted identifiers with concrete numeric values."""
        identifiers = sorted(
            set(_IDENTIFIER_PATTERN.findall(formula)),
            key=len,
            reverse=True,
        )

        result = formula
        for ident in identifiers:
            if ident in _BUILTINS:
                continue

            found, raw_value = FormulaEvaluator._resolve_identifier(ident, output, bindings)
            if not found:
                raise ValueError(f"Unknown identifier in formula: '{ident}'")

            numeric_value = FormulaEvaluator._coerce_numeric(ident, raw_value)
            pattern = re.compile(rf"(?<![a-zA-Z0-9_.]){re.escape(ident)}(?![a-zA-Z0-9_.(])")
            result = pattern.sub(str(numeric_value), result)

        return result

    @staticmethod
    def _safe_eval(expr: str) -> Union[int, float]:
        """Safely evaluate a transformed arithmetic expression via AST inspection."""
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as exc:
            raise ValueError(f"Invalid expression: {expr}") from exc

        evaluated = _SafeEvalVisitor().evaluate_tree(tree)
        if not math.isfinite(evaluated):
            raise ValueError(f"Expression evaluated to non-finite number: {expr}")
        return evaluated


class _SafeEvalVisitor(ast.NodeVisitor):
    """AST visitor allowing only numeric constants, +, -, *, /, unary +/-, and _ceil."""

    def evaluate_tree(self, tree: ast.Expression) -> Union[int, float]:
        """Evaluate a parsed Python expression AST and guarantee a numeric result."""
        return self._eval_child(tree)

    def visit_Expression(self, node: ast.Expression) -> Union[int, float]:
        return self._eval_child(node.body)

    def visit_Constant(self, node: ast.Constant) -> Union[int, float]:
        if isinstance(node.value, bool):
            raise ValueError(f"Unsupported boolean constant: {node.value}")
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Unsupported constant: {node.value!r}")

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Union[int, float]:
        operand = self._eval_child(node.operand)
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return +operand
        raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")

    def visit_BinOp(self, node: ast.BinOp) -> Union[int, float]:
        left = self._eval_child(node.left)
        right = self._eval_child(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise ValueError("Division by zero")
            return left / right
        raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")

    def visit_Call(self, node: ast.Call) -> Union[int, float]:
        if isinstance(node.func, ast.Name) and node.func.id == "_ceil":
            if len(node.args) != 1 or node.keywords:
                raise ValueError("_ceil expects exactly 1 positional argument")
            arg = self._eval_child(node.args[0])
            return math.ceil(arg)
        raise ValueError(f"Unsupported function call: {ast.dump(node.func)}")

    def generic_visit(self, node: ast.AST) -> Union[int, float]:
        raise ValueError(f"Unsupported expression element: {type(node).__name__}")

    def _eval_child(self, node: ast.AST) -> Union[int, float]:
        value = self.visit(node)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Non-numeric sub-expression result: {value!r}")
        return value
