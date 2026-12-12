"""Connects to the cell and prints what it has. Moves nothing."""
import os

from cell_api import Cell

cell = Cell(os.environ.get("CELL_HOST", "192.168.252.29"), os.environ["CELL_TOKEN"])
caps = cell.capabilities()
print(caps["robot"], caps["joint_names"])
print(cell.state()["mode"])
