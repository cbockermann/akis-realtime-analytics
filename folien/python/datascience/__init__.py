#import datascience.tikz
import random
import pandas as pd
from sklearn import datasets
from datascience.zufall import Zufall
import math
from pandas.api.types import is_numeric_dtype
#from datascience.tikz import plot_iris



def gini(left, right):
	sum = left + right
	if sum == 0:
		return 0

	l2 = (left / sum) ** 2
	r2 = (right / sum) ** 2
	return 1 - ((l2) + (r2))


def ball_daten(n=50):
	rnd = random.Random(1)

	# type, min_wght, max_wght, min_size, max_size
	tennis = ('Tennisball', 56, 59.4, 19.95, 20.95)
	basketball = ("Basketball", 567, 650, 75, 78, "rot")
	fussball = ("Fussball", 396, 453, 68, 71, "blau")
	handball = ("Handball", 315, 475, 48, 60, "grau")
	wasserball = ("Wasserball", 400, 450, 68, 71, "gruen")

	balls = [ fussball, basketball, handball ] #('Pétanque', 920, 1000, 70.5 * pi, 80 * pi)]   # 


	xs = []
	ys = []

	data = []
	colors = { "Fussball": "rot", "Tennisball": "blau", "Pétanque": "grau", "Handball": "grau", "Basketball": "blau" }

	for (ball_type, min_weight, max_weight, min_scope, max_scope,color) in balls:
		for k in range(n):
			err = 0
			if rnd.uniform(0,1) > 0.75:
				err = rnd.uniform(0,0.1)

			weight = rnd.uniform(min_weight, max_weight) * (1 + err)
			scope = rnd.uniform(min_scope, max_scope) * (1 + err)
			data.append([weight,scope,ball_type])
			colors[ball_type] = color

	return pd.DataFrame(data, columns=["Gewicht", "Umfang", "Typ"])

def zwei_kreise(n=250, random_state=1):
	X, y = datasets.make_circles(n_samples=n, factor=0.3, noise=0.1, random_state=random_state)

	df = pd.DataFrame(X, columns=['x', 'y'])
	df['class'] = pd.Series(y).map( { 0: 'red', 1: 'blue'})
	return df


def make_datagrid(df,features=['x','y'],step=0.03):
	min_x, max_x = df[df.columns[0]].min(), df[df.columns[0]].max()
	min_y, max_y = df[df.columns[1]].min(), df[df.columns[1]].max()

	print(f"% min_x: {min_x}, max_x: {max_x}")
	print(f"% min_y: {min_y}, max_y: {max_y}")
	x = min_x - step
	y = min_y
	data=[]

	while x < max_x + 2*step:
		y = min_y - step - step
		while y < max_y + step:
			y = y + step
			data.append( [x,y])

		x = x + step
	return data

def make_grid_df(df,features=['x', 'y'], step=0.03):
	return pd.DataFrame(make_datagrid(df, features, step), columns=features)


def smean(s):
    total = sum(s.values)
    return total / len(s.values)

def sdev(s):
    mean = smean(s)
    
    total = 0
    for v in s.values:
        dev = (v - mean)**2
        total = total + dev
        
    return math.sqrt(total / (len(s.values) - 1))

def z_norm_series(s):
	if is_numeric_dtype(s):
		return (s - smean(s)) / sdev(s)
	else:
		return s

def z_norm_df(df):
	out = pd.DataFrame()
	for c in df.columns:
		if is_numeric_dtype(df[c]):
			out[c] = z_norm_series(df[c])
		else:
			out[c] = df[c]
	return out

def sekunden2str(s):
	mins = int((s - s % 60) / 60)
	seks = s % 60
	return f"{mins}:{seks:02.0f}"

def hoerspiele():

	rnd = random.Random(2)
	series = ["Inspektor Hase", "Die drei ???", "TKKG", "Paw Patrol", "Bibi&Tina", "Hanni&Nanni", "Benjamin Blümchen", "Bob the Builder", "Feuerwehrmann Sam"]

	hs = []


	for s in series:
		folgen = rnd.randint(12,50)
		avgTime = rnd.randint(20,30) * 60 + rnd.randint(0,60)

		for f in range(1, folgen + 1):
			hs.append( (s, f, sekunden2str(avgTime + rnd.randint(-5,5) * 20)))

	return hs