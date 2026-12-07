import unittest

class AufgabenTest (unittest.TestCase):

	def __init__(self, function=None, scope=dir("__main__")):
		self.function_ = function
		self.scope_ = scope
		print(f"Test scope is: {self.scope_}")
		self.aufgaben_ = [function]
		pass

	def test_function_exists(self):
		print(f"Testing if function {self.function_} exists in scope: {self.scope_}")
		return self.function_ in self.scope_


	def run_all(self):

		errors = dict()

		errors["function_exists"] = not self.test_function_exists()

		return errors