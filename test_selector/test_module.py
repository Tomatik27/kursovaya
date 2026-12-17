"""Тестовый модуль (класс «Тестовый модуль», стереотип «entity»).

Частный случай модуля проекта: файл test_*.py или *_test.py, содержащий
тесты pytest. Определяет тесты, объявленные в нём по соглашению pytest,
и их идентификаторы по своему синтаксическому дереву: функции test_*
на уровне модуля и методы test_* классов Test*.
"""

from __future__ import annotations

import ast
from typing import List

from .module import ProjectModule
from .test import Test


class TestModule(ProjectModule):
    """Модуль проекта, содержащий тесты pytest."""

    @classmethod
    def from_module(cls, module: ProjectModule) -> "TestModule":
        """Создаёт тестовый модуль на основе уже разобранного модуля проекта."""
        test_module = cls(module.repo_root, module.rel_path)
        test_module._tree = module.tree
        return test_module

    def collect_tests(self) -> List[Test]:
        """Определяет тесты модуля по синтаксическому дереву.

        Берутся функции test_* (в том числе async) на уровне модуля,
        методы test_* в классах Test* и методы test* в наследниках
        unittest.TestCase независимо от имени класса. При ошибке разбора
        возвращается пустой список: файл будет включён целиком по пути
        с предупреждением.
        """
        tests: List[Test] = []
        tree = self.tree
        if tree is None:
            return tests
        for node in tree.body:
            if isinstance(node, _FUNCTIONS) and node.name.startswith("test_"):
                tests.append(Test(self.rel_path, node.name))
            elif isinstance(node, ast.ClassDef):
                tests.extend(self._class_tests(node))
        return tests

    def _class_tests(self, node: ast.ClassDef) -> List[Test]:
        """Тесты класса: Test* (методы test_*) или наследника TestCase (test*)."""
        unittest_class = _is_unittest_class(node)
        if not (unittest_class or node.name.startswith("Test")):
            return []
        prefix = "test" if unittest_class else "test_"
        return [
            Test(self.rel_path, item.name, node.name)
            for item in node.body
            if isinstance(item, _FUNCTIONS) and item.name.startswith(prefix)
        ]


_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _is_unittest_class(node: ast.ClassDef) -> bool:
    """Проверяет, что класс наследует unittest.TestCase (по имени основания)."""
    for base in node.bases:
        name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
        if name == "TestCase":
            return True
    return False
