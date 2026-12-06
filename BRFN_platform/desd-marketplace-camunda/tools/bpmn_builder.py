"""
Small BPMN 2.0 writer used to produce the executable Camunda 8 models.

It emits semantic XML (with zeebe: extensions) *and* full BPMN DI, so the
files open cleanly in Camunda Modeler / Web Modeler with the same layout as
the hand-drawn operational models. After generation the .bpmn files are the
source of truth: edit them in Camunda Modeler as normal.
"""
from html import escape

SIZES = {
    "task": (100, 80), "event": (36, 36), "gateway": (50, 50),
}
TAGS = {
    "start": "startEvent", "end": "endEvent", "boundary": "boundaryEvent",
    "catch": "intermediateCatchEvent", "user": "userTask", "service": "serviceTask",
    "script": "scriptTask", "send": "sendTask", "rule": "businessRuleTask",
    "sub": "subProcess", "xor": "exclusiveGateway", "and": "parallelGateway",
}
RED = 'bioc:stroke="#831311" bioc:fill="#ffcdd2" color:background-color="#ffcdd2" color:border-color="#831311"'
GREEN = 'bioc:stroke="#205022" bioc:fill="#c8e6c9" color:background-color="#c8e6c9" color:border-color="#205022"'
AMBER = 'bioc:stroke="#6b3c00" bioc:fill="#ffe0b2" color:background-color="#ffe0b2" color:border-color="#6b3c00"'
RED_EDGE = 'bioc:stroke="#831311" color:border-color="#831311"'
GREEN_EDGE = 'bioc:stroke="#205022" color:border-color="#205022"'


def x(s):
    return escape(s, quote=True)


# ---------- zeebe extension helpers -------------------------------------
def job(task_type, retries=3):
    return f'<zeebe:taskDefinition type="{task_type}" retries="{retries}" />'


def user_task(form_id, candidate_groups=None):
    out = '<zeebe:userTask />' + f'<zeebe:formDefinition formId="{form_id}" />'
    if candidate_groups:
        out += f'<zeebe:assignmentDefinition candidateGroups="{candidate_groups}" />'
    return out


def io(inputs=(), outputs=()):
    s = "<zeebe:ioMapping>"
    for src, tgt in inputs:
        s += f'<zeebe:input source="{x(src)}" target="{tgt}" />'
    for src, tgt in outputs:
        s += f'<zeebe:output source="{x(src)}" target="{tgt}" />'
    return s + "</zeebe:ioMapping>"


def headers(d):
    return "<zeebe:taskHeaders>" + "".join(
        f'<zeebe:header key="{k}" value="{x(v)}" />' for k, v in d.items()) + "</zeebe:taskHeaders>"


def start_listener(task_type, retries=3):
    return ('<zeebe:executionListeners>'
            f'<zeebe:executionListener eventType="start" retries="{retries}" type="{task_type}" />'
            '</zeebe:executionListeners>')


def feel_script(expression, result):
    return f'<zeebe:script expression="{x(expression)}" resultVariable="{result}" />'


def decision(decision_id, result):
    return f'<zeebe:calledDecision decisionId="{decision_id}" resultVariable="{result}" />'


def multi_instance(collection, element, out_collection=None, out_element=None, sequential=False):
    attrs = f'inputCollection="{x(collection)}" inputElement="{element}"'
    if out_collection:
        attrs += f' outputCollection="{out_collection}" outputElement="{x(out_element)}"'
    seq = ' isSequential="true"' if sequential else ""
    return (f'<bpmn:multiInstanceLoopCharacteristics{seq}><bpmn:extensionElements>'
            f'<zeebe:loopCharacteristics {attrs} /></bpmn:extensionElements>'
            '</bpmn:multiInstanceLoopCharacteristics>')


def timer(expr):
    return ('<bpmn:timerEventDefinition id="{id}_def"><bpmn:timeDuration xsi:type="bpmn:tFormalExpression">'
            f'{x(expr)}</bpmn:timeDuration></bpmn:timerEventDefinition>')


def error_def(ref):
    return f'<bpmn:errorEventDefinition id="{{id}}_def" errorRef="{ref}" />'


def message_def(ref):
    return f'<bpmn:messageEventDefinition id="{{id}}_def" messageRef="{ref}" />'


# ---------- model -----------------------------------------------------------
class Node:
    def __init__(self, id, kind, name, cx, cy, lane=None, ext="", inner="", attrs="",
                 doc="", color=None, parent=None, label=None, size=None, expanded=None):
        self.id, self.kind, self.name, self.lane = id, kind, name, lane
        self.ext, self.inner, self.attrs, self.doc = ext, inner.replace("{id}", id), attrs, doc
        self.color, self.parent, self.label, self.expanded = color, parent, label, expanded
        cat = "event" if kind in ("start", "end", "boundary", "catch") else \
              "gateway" if kind in ("xor", "and") else "task"
        self.cat = cat
        w, h = size or SIZES[cat]
        self.w, self.h = w, h
        self.x, self.y = cx - w / 2, cy - h / 2
        self.cx, self.cy = cx, cy

    # anchor points
    def r(self): return (self.x + self.w, self.cy)
    def l(self): return (self.x, self.cy)
    def t(self): return (self.cx, self.y)
    def b(self): return (self.cx, self.y + self.h)


class Model:
    def __init__(self, def_id, process_id, process_name, participant_name, version="8.7.0"):
        self.def_id, self.process_id, self.process_name = def_id, process_id, process_name
        self.participant_name, self.version = participant_name, version
        self.nodes, self.flows, self.lanes, self.pools, self.msg_flows = {}, [], [], [], []
        self.errors, self.messages, self.main_pool = [], [], None
        self.process_doc = ""

    def add(self, *args, **kw):
        n = Node(*args, **kw)
        assert n.id not in self.nodes, n.id
        self.nodes[n.id] = n
        return n

    def __getitem__(self, k):
        return self.nodes[k]

    def flow(self, id, src, tgt, wps, name=None, cond=None, default=False, label=None, color=None, parent=None):
        self.flows.append(dict(id=id, src=src, tgt=tgt, wps=wps, name=name, cond=cond,
                               default=default, label=label, color=color, parent=parent))

    def message_flow(self, id, src, tgt, wps, name=None, label=None):
        self.msg_flows.append(dict(id=id, src=src, tgt=tgt, wps=wps, name=name, label=label))

    # ---------------- XML ----------------
    def _node_xml(self, n, defaults):
        tag = TAGS[n.kind]
        attrs = f'id="{n.id}"'
        if n.name:
            attrs += f' name="{x(n.name)}"'
        if n.id in defaults:
            attrs += f' default="{defaults[n.id]}"'
        if n.attrs:
            attrs += " " + n.attrs
        body = ""
        if n.doc:
            body += f"<bpmn:documentation>{x(n.doc)}</bpmn:documentation>"
        if n.ext:
            body += f"<bpmn:extensionElements>{n.ext}</bpmn:extensionElements>"
        for f in self.flows:
            if f["tgt"] == n.id:
                body += f"<bpmn:incoming>{f['id']}</bpmn:incoming>"
        for f in self.flows:
            if f["src"] == n.id:
                body += f"<bpmn:outgoing>{f['id']}</bpmn:outgoing>"
        body += n.inner
        if n.kind == "sub":
            body += self._flow_elements(n.id, defaults)
        return f"<bpmn:{tag} {attrs}>{body}</bpmn:{tag}>"

    def _flow_xml(self, f):
        attrs = f'id="{f["id"]}" sourceRef="{f["src"]}" targetRef="{f["tgt"]}"'
        if f["name"]:
            attrs += f' name="{x(f["name"])}"'
        if f["cond"]:
            return (f"<bpmn:sequenceFlow {attrs}><bpmn:conditionExpression xsi:type=\"bpmn:tFormalExpression\">"
                    f"{x(f['cond'])}</bpmn:conditionExpression></bpmn:sequenceFlow>")
        return f"<bpmn:sequenceFlow {attrs} />"

    def _flow_elements(self, parent, defaults):
        s = ""
        for n in self.nodes.values():
            if n.parent == parent:
                s += self._node_xml(n, defaults)
        for f in self.flows:
            if f["parent"] == parent:
                s += self._flow_xml(f)
        return s

    def to_xml(self):
        defaults = {f["src"]: f["id"] for f in self.flows if f["default"]}
        # every flow inherits the parent of its source node
        for f in self.flows:
            f["parent"] = self.nodes[f["src"]].parent
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
               'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" '
               'xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" '
               'xmlns:di="http://www.omg.org/spec/DD/20100524/DI" '
               'xmlns:zeebe="http://camunda.org/schema/zeebe/1.0" '
               'xmlns:modeler="http://camunda.org/schema/modeler/1.0" '
               'xmlns:bioc="http://bpmn.io/schema/bpmn/biocolor/1.0" '
               'xmlns:color="http://www.omg.org/spec/BPMN/non-normative/color/1.0" '
               'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
               f'id="{self.def_id}" targetNamespace="http://bpmn.io/schema/bpmn" '
               'exporter="Camunda Modeler" exporterVersion="5.31.0" '
               f'modeler:executionPlatform="Camunda Cloud" modeler:executionPlatformVersion="{self.version}">']
        # collaboration
        out.append(f'<bpmn:collaboration id="Collaboration_{self.process_id}">')
        out.append(f'<bpmn:participant id="Participant_{self.process_id}" name="{x(self.participant_name)}" '
                   f'processRef="{self.process_id}" />')
        for p in self.pools:
            doc = f"<bpmn:documentation>{x(p['doc'])}</bpmn:documentation>" if p.get("doc") else ""
            out.append(f'<bpmn:participant id="{p["id"]}" name="{x(p["name"])}">{doc}</bpmn:participant>')
        for m in self.msg_flows:
            nm = f' name="{x(m["name"])}"' if m["name"] else ""
            out.append(f'<bpmn:messageFlow id="{m["id"]}"{nm} sourceRef="{m["src"]}" targetRef="{m["tgt"]}" />')
        out.append("</bpmn:collaboration>")
        # process
        out.append(f'<bpmn:process id="{self.process_id}" name="{x(self.process_name)}" isExecutable="true">')
        if self.process_doc:
            out.append(f"<bpmn:documentation>{x(self.process_doc)}</bpmn:documentation>")
        out.append(f'<bpmn:laneSet id="LaneSet_{self.process_id}">')
        for ln in self.lanes:
            refs = "".join(f"<bpmn:flowNodeRef>{n.id}</bpmn:flowNodeRef>"
                           for n in self.nodes.values() if n.lane == ln["id"] and n.parent is None)
            out.append(f'<bpmn:lane id="{ln["id"]}" name="{x(ln["name"])}">{refs}</bpmn:lane>')
        out.append("</bpmn:laneSet>")
        out.append(self._flow_elements(None, defaults))
        out.append("</bpmn:process>")
        for e in self.errors:
            out.append(f'<bpmn:error id="{e[0]}" name="{x(e[1])}" errorCode="{e[2]}" />')
        for m in self.messages:
            if len(m) > 2:
                out.append(f'<bpmn:message id="{m[0]}" name="{m[1]}"><bpmn:extensionElements>'
                           f'<zeebe:subscription correlationKey="{x(m[2])}" /></bpmn:extensionElements></bpmn:message>')
            else:
                out.append(f'<bpmn:message id="{m[0]}" name="{m[1]}" />')
        # DI
        out.append(f'<bpmndi:BPMNDiagram id="BPMNDiagram_{self.process_id}">')
        out.append(f'<bpmndi:BPMNPlane id="BPMNPlane_{self.process_id}" bpmnElement="Collaboration_{self.process_id}">')
        mp = self.main_pool
        out.append(self._shape(f"Participant_{self.process_id}", mp, horizontal=True))
        for ln in self.lanes:
            out.append(self._shape(ln["id"], ln["bounds"], horizontal=True))
        for p in self.pools:
            out.append(self._shape(p["id"], p["bounds"], horizontal=True))
        for n in self.nodes.values():
            if n.parent is None:
                out.append(self._node_shape(n))
        for f in self.flows:
            if f["parent"] is None:
                out.append(self._edge(f))
        for m in self.msg_flows:
            out.append(self._edge(m))
        out.append("</bpmndi:BPMNPlane></bpmndi:BPMNDiagram>")
        # one extra plane per collapsed sub-process
        for n in self.nodes.values():
            if n.kind == "sub" and not n.expanded:
                out.append(f'<bpmndi:BPMNDiagram id="BPMNDiagram_{n.id}">'
                           f'<bpmndi:BPMNPlane id="BPMNPlane_{n.id}" bpmnElement="{n.id}">')
                for c in self.nodes.values():
                    if c.parent == n.id:
                        out.append(self._node_shape(c))
                for f in self.flows:
                    if f["parent"] == n.id:
                        out.append(self._edge(f))
                out.append("</bpmndi:BPMNPlane></bpmndi:BPMNDiagram>")
        out.append("</bpmn:definitions>")
        return "\n".join(out)

    # ---------------- DI helpers ----------------
    @staticmethod
    def _bounds(b):
        return f'<dc:Bounds x="{b[0]:g}" y="{b[1]:g}" width="{b[2]:g}" height="{b[3]:g}" />'

    def _shape(self, el, b, horizontal=False, extra=""):
        hz = ' isHorizontal="true"' if horizontal else ""
        return f'<bpmndi:BPMNShape id="{el}_di" bpmnElement="{el}"{hz}{extra}>{self._bounds(b)}</bpmndi:BPMNShape>'

    def _node_shape(self, n):
        extra = ""
        if n.kind == "sub":
            extra += f' isExpanded="{"true" if n.expanded else "false"}"'
        if n.color:
            extra += " " + {"red": RED, "green": GREEN, "amber": AMBER}[n.color]
        label = ""
        if n.name and n.cat in ("event", "gateway"):
            if n.label:
                lx, ly, lw, lh = n.label
            else:
                lw, lh = 90, 27
                lx, ly = n.cx - lw / 2, n.y + n.h + 4
            label = f"<bpmndi:BPMNLabel>{self._bounds((lx, ly, lw, lh))}</bpmndi:BPMNLabel>"
        return (f'<bpmndi:BPMNShape id="{n.id}_di" bpmnElement="{n.id}"{extra}>'
                f"{self._bounds((n.x, n.y, n.w, n.h))}{label}</bpmndi:BPMNShape>")

    def _edge(self, f):
        extra = ""
        if f.get("color"):
            extra = " " + {"red": RED_EDGE, "green": GREEN_EDGE}[f["color"]]
        wps = "".join(f'<di:waypoint x="{p[0]:g}" y="{p[1]:g}" />' for p in f["wps"])
        label = ""
        if f.get("name"):
            if f.get("label"):
                lx, ly = f["label"]
            else:
                (x1, y1), (x2, y2) = f["wps"][0], f["wps"][1]
                lx, ly = (x1 + x2) / 2 + 4, (y1 + y2) / 2 - 18
            lw = max(30, 6.2 * len(f["name"]))
            label = f"<bpmndi:BPMNLabel>{self._bounds((lx, ly, lw, 14))}</bpmndi:BPMNLabel>"
        return f'<bpmndi:BPMNEdge id="{f["id"]}_di" bpmnElement="{f["id"]}"{extra}>{wps}{label}</bpmndi:BPMNEdge>'
