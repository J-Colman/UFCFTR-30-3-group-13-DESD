"""Evaluates the group's delivery-options decision (COLLECT hit policy) for the scenario tests."""
import os
import xml.etree.ElementTree as ET

from marketplace.config import PROJECT

NS = {"d": "https://www.omg.org/spec/DMN/20191111/MODEL/"}


def evaluate(producer):
    table = ET.parse(os.path.join(PROJECT, "dmn", "delivery-options.dmn")).getroot() \
        .find(".//d:decisionTable", NS)
    assert table.get("hitPolicy") == "COLLECT"
    value = producer["offersDelivery"]
    result = []
    for rule in table.findall("d:rule", NS):
        entry = rule.find("d:inputEntry/d:text", NS).text.strip()
        if entry == "-" or (entry == "true" and value is True) or (entry == "false" and value is False):
            result.append(rule.find("d:outputEntry/d:text", NS).text.strip().strip('"'))
    return result
