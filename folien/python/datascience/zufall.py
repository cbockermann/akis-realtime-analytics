import numpy.random
from pandas import DataFrame, Series
from sklearn.base import BaseEstimator, ClassifierMixin

class Zufall(BaseEstimator, ClassifierMixin):
    """
    Diese Klasse implementiert ein ganz einfache Zufallsmodell. In der
    fit(X,y) Methode werden einfach nur die Label Werte aus der y Series
    gesammelt.
    
    In der predict(x) Methode wird eine Series gebildet, die für jeden
    Input des DataFrame/der Series x ein zufällig gewählten Label Wert
    aus der fit(..) Phase vorhersagt.
    """

    def __init__(self):
        self.classes = dict()
        pass

    
    def fit(self, Xs, ys=None):
        """
        Diese Method extrahiert aus der Series ys die Label-Werte und
        speichert diese als Menge vom Typ str.
        """

        # collect all values from the Y column in a list
        #
        size = len(Xs)
#        print(f"Training model from {size} samples")
        for y in list(ys.values):
            label = str(y)
            if label not in self.classes:
                index = len(self.classes)
                self.classes[label] = index
                print(f"Adding class {label} = {index}")
            
        count = len(self.classes)
        print( f"Model {self} is now aware of {count} classes!")
        for key in self.classes.keys():
            value = self.classes[key]
            print(f"class {key} = {value}")

        
    def _random_pick(self):
        labels = list(self.classes)  # pick a random index of the list and return the class label
        labels.sort()
#        print( f" x = {x}")
        idx = numpy.random.randint(0, len(labels))
        return labels[idx]
    
    def _predict_row(self, row, columns):
        print( f" columns = {columns}")
#        print( f" row = {row}")

        idx = list(columns)

        sepal_length = row[idx.index('sepal_length')]
        sepal_width = row[idx.index('sepal_width')]

#        print( f" sepal_length = {sepal_length}, sepal_width={sepal_width}")
        
        if  0.5 * sepal_width / sepal_length < .3:
            return self.classes['virginica']
        else:
            return self.classes['setosa']
        return self.classes['setosa']

    def predict(self, xs):
        """
        Diese Method bekommt einen DataFrame/eine Series xs und liefert eine Series
        zurück, die für jedes Element aus xs einen zufälligen Label-Wert enthält.
        
        Dabei wird der index von xs für die zurückgegebene Series wiederverwendet!
        """
        rows = len(xs)
#        print(f"Predicting {rows} rows")

        # Create a list of the class labels we've seen during training
        # 
        labels = list(self.classes)  # pick a random index of the list and return the class label
        return Series([self._predict_row(row, xs.columns) for row in xs.values], index=xs.index)
#        return Series([self._random_pick(x) for x in xs.values], index=x.index)