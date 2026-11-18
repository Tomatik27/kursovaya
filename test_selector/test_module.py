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

        Берутся функции с именем test_* на уровне модуля и методы test_*
        в классах с именем Test*. При ошибке разбора возвращается пустой
        список: файл будет включён целиком по пути с предупреждением.
        """
        tests: List[Test] = []
        tree = self.tree
        if tree is None:
            return tests
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                tests.append(Test(self.rel_path, node.name))
            elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name.startswith(
                        "test_"
                    ):
                        tests.append(Test(self.rel_path, item.name, node.name))
        return tests
