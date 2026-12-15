# -*- coding: utf-8 -*-
"""Три формата одной и той же книги: JSON, XML и pickle."""

import json
import pickle
import xml.etree.ElementTree as ET

from kitchenlib.qty import plain_amount


def to_json(recipes):
    return json.dumps(recipes, ensure_ascii=False, indent=2)


def to_xml(recipes):
    root = ET.Element("recipes")
    for recipe in recipes:
        node = ET.SubElement(root, "recipe", title=recipe["title"], portions=str(recipe["portions"]))
        ET.SubElement(node, "steps").text = recipe["steps"]
        items = ET.SubElement(node, "ingredients")
        for item in recipe["ingredients"]:
            ET.SubElement(
                items, "item", name=item["name"], amount=plain_amount(item["amount"]), unit=item["unit"]
            )
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def to_pickle(recipes):
    return pickle.dumps(recipes, protocol=pickle.HIGHEST_PROTOCOL)
