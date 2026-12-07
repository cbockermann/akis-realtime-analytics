import pandas as pd
import numpy as np
import unittest
from pandas import Series, DataFrame
from datascience.tests.test import AufgabenTest
import __main__ as notebook
import inspect
from IPython.core.display import display, HTML

_VERSION = "0.0.1"
print( f"Loading  datascience.tests  Version {_VERSION}" )


def eval_dataframe(df, exp_df):
	"""
	Diese Funktion vergleicht zwei DataFrames. Der erste ist der actual dataframe,
	der zweite enthält die erwarteten Werte.

	Die Funktion gibt eine Series zurück, die für jede Spalte des exp_df einen
	Score zwischen 0 und 1 enthält. 1 entspricht dabei einer vollständigen Übereinstimmung
	mit der entsprechenden Spalte des df
	"""
	results = []

	for c in exp_df.columns:
		if c not in df.columns:
			results.append(0)
		else:
			totalLen = len(exp_df)
			lenEq = len(exp_df[ exp_df[c] == df[c]])
			results.append( lenEq / totalLen )

	return Series(results, index=exp_df.columns)


def function_exists(fn, scope=None):
	"""
	Diese Funktion überprüft, ob eine Funktion mit dem angegebenen Namen `fn`
	im aktuellen (globalen) scope existiert.

	Über den Parameter `scope` kann auch ein anderes Paket für den Check
	angegeben werden.
	"""
	print(dir())

	if scope is not None and fn in dir(scope):
		print( f"checking for fn '{fn}' in dir(scope)")
		return True

	print( f"checking for fn '{fn}' in dir()")
	if fn in dir():
		return True

	print( f"checking for fn '{fn}' in globals()")
	if fn in globals():
		return True

	print( f"function {fn} not found")
	return False

def get_variable(name):

	context = inspect.getmembers(notebook)
	variables = dict(context)
	if name in variables:
		val = variables[name]
		return variables[name]
	else:
		return None

def is_function(name):
	context = inspect.getmembers(notebook)
	variables = dict(context)

	fn = variables[name]
	return inspect.isfunction(fn)	


def assert_variable_instance(name, clazz):
	context = inspect.getmembers(notebook)
	variables = dict(context)

	errors = []

	if name in variables:
		var = variables[name]
		varType = type(var)
		if not isinstance(var, clazz):
			errors.append( f"Variable '{name}' ist nicht vom Type {clazz} (Typ is: {varType})!")
	else:
		errors.append(f"Variable '{name}' ist nicht definiert!")

	return (name, clazz, errors)


def assert_variable_series(name, series, check_index=True):

	(vname, clazz, errors) = assert_variable_instance(name, pd.Series)

	var = get_variable(name)
	if var is not None:
		i = 0
		for (v,e) in zip(get_variable(name).values, series.values):
			if v != e:
				errors.append( f"Falscher Wert an Position {i}: {v} (erwarteter Wert: {e})!")
			i = i + 1

		if check_index:
			errors = errors + assert_variable_index(name, series.index)

	return errors

def assert_variable_index(name, index):
	errors = []

	var = get_variable(name)
	if var is not None:
		v_index = var.index
		i = 0
		for (v_i,e_i) in zip(var.index, index):
			if not compare_numbers(v_i, e_i):
				errors.append( f"Index an Position {i} stimmt nicht überein! Gefunden: {v_i}, erwartet: {e_i}")
			i = i + 1
	return errors

def compare_numbers(v1, v2):
	if np.isnan(v1) and np.isnan(v2):
		return true
	return v1 == v2

class ErrorReport:

	def __init__(self, title, errors):
		self.title = title
		self.errors = errors

	def repr(self):
		return self._repr_html_()

	def _repr_html_(self):
		s = "<div style='padding: 10px;'>"
		s = s + "<h3>Fehlerbericht von " + self.title + "</h3>"
		if len(self.errors) > 0:
			s = s + "<table>"
			for e in self.errors:
				s = s + f"<tr><td><span style='color: red;'>{e}</span></td></tr>"
			s = s + "</table>"
			s = s + "</div>"
		else:
			s = s + "<p>Keine Fehler gefunden.</p>"

		return s

exp_series1 = pd.Series([4,8,7])
exp_series2 = pd.Series([1,-3,-2,5])
exp_series3 = exp_series1 + exp_series2

def Aufgabe1():
	errors = assert_variable_series("series1", exp_series1)
	return ErrorReport("Aufgabe1", errors)


def Aufgabe2():
#	exp = pd.Series([1,-3,-2,5])
	return ErrorReport("Aufgabe2", assert_variable_series("series2", exp_series2))

def Aufgabe3():
	errors = assert_variable_series( "series1", exp_series1)
	errors = errors + assert_variable_series( "series2", exp_series2)
	errors = errors + assert_variable_series( "series3", exp_series3)
	return ErrorReport("Aufgabe3", errors)


_aufgaben = []
for f in dir():
	if f.startswith("Aufgabe"):
		_aufgaben.append(f)

n_aufgaben = len(_aufgaben)
print(f"Tests für {n_aufgaben} Aufgaben geladen:")
for a in _aufgaben:
	print( f"   '{a}'")