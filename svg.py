"""Drawings: an asset's SVG file, read once, and written into each frame with the kit's changes.

A drawing's parts are its elements with an id, outside <defs>: the kit finds a part by its id to move, swap, show or
hide it (the asset's .toml says which part does what). A part's display attribute is ignored, so a part can be hidden
in an editor and still be shown when a strip calls for it. The ids themselves are not written out.

What <defs> holds (gradients, clip paths, figures drawn many times) is written into a frame only when something drawn
uses it, its ids prefixed with the asset's name, so two assets never clash. Anything an element refers to by id
(url(#id), href="#id") must be in <defs>. Only SVG is kept: an editor's own elements and attributes are dropped.
"""
import re
import xml.etree.ElementTree as ET

from parts import StripError

SVG_NS = '{http://www.w3.org/2000/svg}'
XLINK_HREF = '{http://www.w3.org/1999/xlink}href'
URL = re.compile(r'url\(#([^)]+)\)')
INLINE = {'text', 'tspan', 'textPath', 'title', 'desc'}    # written on one line, their words kept as they are
SKIP = {'metadata', 'title', 'desc'}               # never drawn
COORDS = {'rect': (('x', 'y'),), 'circle': (('cx', 'cy'),), 'ellipse': (('cx', 'cy'),), 'use': (('x', 'y'),),
          'image': (('x', 'y'),), 'text': (('x', 'y'),), 'line': (('x1', 'y1'), ('x2', 'y2'))}    # a shape's place


class Node:
    """An SVG element: its tag, its attributes in order, its children, its words, and its part id (or None)."""

    def __init__(self, tag, attrs, part=None):
        self.tag, self.attrs, self.part = tag, attrs, part
        self.children, self.text, self.tail = [], None, None


class Rules:
    """The kit's changes to a drawing, by part id."""

    def __init__(self):
        self.hide = set()       # parts not drawn
        self.swap = {}          # part: the part drawn in its place
        self.wrap = {}          # part: transforms it is drawn inside, outermost first
        self.attrs = {}         # part: {attribute: value}, set or replaced
        self.text = {}          # part: its words
        self.move = {}          # part: (dx, dy) it slides: its shapes by their own coordinates, a curve by a transform
        self.squash = {}        # part: how far the circles in it close, 0 open to 1 shut (eyes blinking)
        self.draw = {}          # part: SVG text drawn in its place


class Drawing:
    def __init__(self, path, prefix):
        self.path, self.prefix = path, prefix
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as e:
            raise StripError(f'cannot read the drawing {path}: {e}') from None
        if root.tag != SVG_NS + 'svg':
            raise StripError(f'{path} is not an SVG drawing')
        self.defs, self.parts, self.ancestors = {}, {}, {}
        self.body = [n for n in (self._read(child, [], False) for child in root) if n is not None]
        names = set()
        for node in self.defs.values():
            self._ids(node, names)
        for node in list(self.defs.values()) + self.body:
            self._prefix(node, names)

    def _read(self, el, above, in_defs):
        if not el.tag.startswith(SVG_NS):
            return None                                     # an editor's own element
        tag = el.tag[len(SVG_NS):]
        if tag == 'defs':
            for child in el:
                node = self._read(child, [], True)
                if node is not None:
                    if 'id' not in node.attrs:
                        raise StripError(f'{self.path}: everything in <defs> needs an id')
                    self.defs[node.attrs['id']] = node
            return None
        if tag in SKIP:
            return None
        attrs = {}
        for key, value in el.attrib.items():
            if key == XLINK_HREF:
                attrs['href'] = value
            elif not key.startswith('{'):
                attrs[key] = value
        part = None
        if not in_defs and 'id' in attrs:
            part = attrs.pop('id')
            if part in self.parts:
                raise StripError(f'{self.path}: two parts have the id "{part}"')
        node = Node(tag, attrs, part)
        node.text = el.text
        if part:
            self.parts[part] = node
            self.ancestors[part] = list(above)
        inner = above + [part] if part else above
        for child in el:
            sub = self._read(child, inner, in_defs)
            if sub is not None:
                sub.tail = child.tail
                node.children.append(sub)
        return node

    def _ids(self, node, names):
        if 'id' in node.attrs:
            names.add(node.attrs['id'])
        for child in node.children:
            self._ids(child, names)

    def _prefix(self, node, names):
        def ref(name):
            if name not in names:
                raise StripError(f'{self.path}: "#{name}" is used, but <defs> has no "{name}"')
            return f'{self.prefix}-{name}'
        for key, value in node.attrs.items():
            if key == 'id':
                node.attrs[key] = f'{self.prefix}-{value}'
            elif key == 'href' and value.startswith('#'):
                node.attrs[key] = '#' + ref(value[1:])
            elif 'url(#' in value:
                node.attrs[key] = URL.sub(lambda m: f'url(#{ref(m.group(1))})', value)
        for child in node.children:
            self._prefix(child, names)

    def has(self, part):
        return part in self.parts

    def need(self, part, where):
        if part not in self.parts:
            raise StripError(f'{where} names the part "{part}", but {self.path} has no part with that id')
        return self.parts[part]

    def write(self, rules=None, depth=1):
        """The drawing as SVG text with the kit's changes, and the defs it uses ({prefixed id: SVG text})."""
        rules = rules or Rules()
        out, used = [], set()
        for node in self.body:
            self._node(node, rules, depth, out, used, None)
        return '\n'.join(out), self.defs_for(used)

    def inline(self, name, attrs, depth=1):
        """One of the drawing's defs drawn in place, with more attributes: a figure placed, faded or lit."""
        node = self.defs[name]
        extra = Node(node.tag, {k: v for k, v in node.attrs.items() if k != 'id'} | attrs)
        extra.children, extra.text = node.children, node.text
        out, used = [], set()
        self._node(extra, Rules(), depth, out, used, None)
        return '\n'.join(out), self.defs_for(used)

    def ref(self, name):
        """The prefixed id a frame uses for one of the drawing's defs."""
        if name not in self.defs:
            raise StripError(f'{self.path}: <defs> has no "{name}"')
        return f'{self.prefix}-{name}'

    def defs_for(self, used):
        """{prefixed id: SVG text} for the defs used, and those they use in turn."""
        found, todo = {}, list(used)
        by_id = {f'{self.prefix}-{k}': v for k, v in self.defs.items()}
        while todo:
            name = todo.pop()
            if name in found or name not in by_id:
                continue
            node = by_id[name]
            lines, more = [], set()
            self._node(node, Rules(), 0, lines, more, None)
            found[name] = '\n    '.join(lines)
            todo += more
        return {k: found[k] for k in sorted(found)}

    def _node(self, node, rules, depth, out, used, squash, shift=(0, 0)):
        part = node.part
        if part:
            if part in rules.hide:
                return
            if part in rules.swap:
                node = self.parts[rules.swap[part]]
                part = node.part
            if part in rules.move:
                dx, dy = rules.move[part]
                shift = (shift[0] + dx, shift[1] + dy)
            squash = rules.squash.get(part, squash)
        pad = '  ' * depth
        wraps = list(rules.wrap.get(part, ()) if part else ())
        inner_shift = (0, 0)
        if shift != (0, 0):
            if node.tag in COORDS and 'transform' not in node.attrs and movable(node, shift):
                pass                                        # a shape: moved by its own coordinates, below
            elif node.tag == 'g' and 'transform' not in node.attrs:
                inner_shift, shift = shift, (0, 0)          # a group: each of its shapes moved
            else:
                wraps.append(f'translate({shift[0]:g} {shift[1]:g})')    # a curve: moved by a transform
                shift = (0, 0)
        for transform in wraps:
            out.append(f'{pad}<g transform="{transform}">')
            depth += 1
            pad = '  ' * depth
        if part and part in rules.draw:
            out.append(pad + rules.draw[part])
        else:
            attrs = dict(node.attrs)
            if part:
                attrs.pop('display', None)
                if 'style' in attrs:
                    attrs['style'] = re.sub(r'display\s*:\s*[a-z]+\s*;?', '', attrs['style']).strip()
                    if not attrs['style']:
                        del attrs['style']
                for key, value in rules.attrs.get(part, {}).items():
                    if value is None:
                        attrs.pop(key, None)
                    else:
                        attrs[key] = value
            tag = node.tag
            if shift != (0, 0):
                for pair in COORDS[tag]:
                    for name, d in zip(pair, shift):
                        if d:
                            attrs[name] = f'{float(attrs.get(name, 0)) + d:g}'
            if squash is not None and tag == 'circle':      # an eye closing: a circle squashed to an ellipse
                r = float(attrs.pop('r'))
                rest = {k: v for k, v in attrs.items() if k not in ('cx', 'cy')}
                attrs = {'cx': attrs.get('cx', '0'), 'cy': attrs.get('cy', '0'), 'rx': attrs_num(r),
                         'ry': f'{max(1.5, r * (1 - squash)):.2f}'} | rest
                tag = 'ellipse'
            for value in attrs.values():
                used.update(URL.findall(value))
            if attrs.get('href', '').startswith('#'):
                used.add(attrs['href'][1:])
            head = f'<{tag}' + ''.join(f' {k}="{quote(v)}"' for k, v in attrs.items())
            words = rules.text.get(part) if part else None
            if words is not None:
                out.append(f'{pad}{head}>{escape(words)}</{tag}>')
            elif tag in INLINE:
                out.append(f'{pad}{head}>{self._inline(node)}</{tag}>')
            elif not node.children:
                out.append(f'{pad}{head}/>')
            else:
                out.append(f'{pad}{head}>')
                for child in node.children:
                    self._node(child, rules, depth + 1, out, used, squash, inner_shift)
                out.append(f'{pad}</{tag}>')
        for _ in wraps:
            depth -= 1
            out.append('  ' * depth + '</g>')

    def _inline(self, node):
        text = escape(node.text or '')
        for child in node.children:
            attrs = ''.join(f' {k}="{quote(v)}"' for k, v in child.attrs.items())
            text += f'<{child.tag}{attrs}>{self._inline(child)}</{child.tag}>' + escape(child.tail or '')
        return text


def movable(node, shift):
    """Whether a shape's coordinates are plain numbers, so it can be slid by them."""
    for pair in COORDS[node.tag]:
        for name, d in zip(pair, shift):
            if d:
                try:
                    float(node.attrs.get(name, 0))
                except ValueError:
                    return False
    return True


def attrs_num(x):
    return str(int(x)) if x == int(x) else repr(x)


def escape(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def quote(value):
    return escape(value).replace('"', '&quot;')
