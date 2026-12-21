"""Script and styles of the dashboard tables: a filter in each header and ten rows in view.

Plain JavaScript written into the page, so that the HTML still works offline. It acts on the
tables inside ``.tablewrap``; without JavaScript they are complete, with no filters.

The value of a cell is its text, or its ``data-v`` attribute when the text is not what one would
filter by; ``data-v`` can hold several values separated by ``|`` (the skills of an ad). The columns
whose header is ``#`` (the position in the ranking) have no filter.

The rows with the class ``ai`` (ads of training AI) are hidden while the ``.hide-ai`` boxes are
ticked. A page without boxes shows them all.
"""

CSS = """
.fbtn { border: 0; background: none; color: #8a8a8a; cursor: pointer; font-size: 11px;
        padding: 2px 3px; margin-left: 1px; border-radius: 4px; line-height: 1; }
/* Room for the buttons in the tables with a column per level */
.top10 th, .top10 td { padding-left: 5px; padding-right: 5px; }
.top10 .fbtn { margin-left: 0; padding: 2px 1px; }
.fbtn:hover, .fbtn[aria-expanded=true] { background: #e9eef6; color: #1b64be; }
.fbtn.on { background: #1b64be; color: #fff; }
.fbar { color: #666666; font-size: 13px; margin: 6px 0; }
.level .fbar { margin: 0 12px 8px; }
.fbar button { border: 0; background: none; color: #1b64be; cursor: pointer;
        font: inherit; padding: 0; text-decoration: underline; }
.fpop { position: absolute; z-index: 10; width: 240px; box-sizing: border-box; padding: 8px;
        background: #fff; border: 1px solid rgba(11,11,11,0.20); border-radius: 8px;
        box-shadow: 0 6px 20px rgba(0,0,0,0.15); font-size: 13px; }
.fpop input[type=search] { width: 100%; box-sizing: border-box; padding: 5px 7px; font: inherit;
        border: 1px solid #cccccc; border-radius: 5px; }
.fpop label { display: flex; gap: 6px; align-items: baseline; padding: 3px 2px; cursor: pointer; }
.fpop label:hover { background: #f3f6fb; }
.fpop label span { flex: 1; overflow-wrap: anywhere; }
.fpop label small { color: #8a8a8a; }
.fpop .fall { border-bottom: 1px solid #e7e7e7; font-weight: 600; margin-top: 4px; }
.fpop .flist { max-height: 220px; overflow: auto; margin: 2px 0 6px; }
"""

SCRIPT = """<script>
(function () {
  var EMPTY = '(vacío)';
  var open = null;  // the only list open: {button, pop, place}
  var boxes = Array.from(document.querySelectorAll('.hide-ai input'));
  var hideAi = boxes.length > 0;
  var tables = [];  // the function that filters each table again

  // The ads wrap to several lines, so the height of ten rows is measured rather than fixed
  function fitTenRows() {
    document.querySelectorAll('.fit10').forEach(function (wrap) {
      if (!wrap.offsetParent) return;  // folded: measured when it opens
      var rows = wrap.querySelectorAll('tbody tr:not([hidden])');
      if (rows.length <= 10) { wrap.style.maxHeight = 'none'; return; }
      wrap.scrollTop = 0;
      var top = wrap.querySelector('table').getBoundingClientRect().top;
      wrap.style.maxHeight = Math.ceil(rows[9].getBoundingClientRect().bottom - top) + 1 + 'px';
    });
  }

  function plain(text) {  // the search ignores case and accents
    return text.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g, '');
  }

  function band(value) {  // salary bands by amount: "<30k", "30-40k", ">80k"
    var match = /^([<>]?)(\\d+)(-\\d+)?k$/.exec(value);
    return match ? +match[2] + {'<': -0.5, '>': 0.5, '': 0}[match[1]] : null;
  }

  function sorted(values) {
    var dates = values.every(function (v) { return v === EMPTY || /^\\d{4}-\\d\\d-\\d\\d$/.test(v); });
    return values.sort(function (a, b) {
      if (a === EMPTY || b === EMPTY) return (a === EMPTY) - (b === EMPTY);
      if (band(a) !== null && band(b) !== null) return band(a) - band(b);
      return (dates ? -1 : 1) * a.localeCompare(b, 'es', {numeric: true});
    });
  }

  function close() {
    if (!open) return;
    open.pop.remove();
    open.button.setAttribute('aria-expanded', 'false');
    open = null;
  }

  function setUp(wrap) {
    var heads = Array.from(wrap.querySelectorAll('thead th'));
    var rows = Array.from(wrap.querySelectorAll('tbody tr')).map(function (tr) {
      return {tr: tr, values: Array.from(tr.cells).map(function (td) {
        var text = td.hasAttribute('data-v') ? td.getAttribute('data-v') : td.textContent;
        return text.split(td.hasAttribute('data-v') ? '|' : '\\n').map(function (v) {
          return v.trim() || EMPTY;
        });
      })};
    });
    var chosen = {};  // column -> Set of the values ticked; no entry: no filter
    var buttons = {};
    var bar = document.createElement('p');
    bar.className = 'fbar';
    bar.hidden = true;
    var count = document.createElement('span');
    var reset = document.createElement('button');
    reset.type = 'button';
    reset.textContent = 'Quitar filtros';
    reset.addEventListener('click', function () { close(); chosen = {}; apply(); });
    bar.append(count, ' · ', reset);
    wrap.before(bar);

    var ofAi = rows.filter(function (row) { return row.tr.classList.contains('ai'); }).length;
    var level = wrap.closest('details.level');
    var hiddenAi = document.createElement('span');  // so that the count of the heading adds up
    if (ofAi && boxes.length && level) {
      hiddenAi.textContent = ' · ' + ofAi + ' de entrenar IA ' + (ofAi === 1 ? 'oculta' : 'ocultas');
      level.querySelector('summary').append(hiddenAi);
    }

    function passes(row, except) {
      if (hideAi && row.tr.classList.contains('ai')) return false;
      return Object.keys(chosen).every(function (col) {
        return +col === except || row.values[col].some(function (v) { return chosen[col].has(v); });
      });
    }

    function apply() {
      var shown = 0;
      rows.forEach(function (row) {
        row.tr.hidden = !passes(row, -1);
        if (!row.tr.hidden) shown += 1;
      });
      Object.keys(buttons).forEach(function (col) {
        buttons[col].classList.toggle('on', col in chosen);
      });
      bar.hidden = !Object.keys(chosen).length;
      hiddenAi.hidden = !hideAi;
      count.textContent = 'Filtrado: ' + shown + ' de ' + (rows.length - (hideAi ? ofAi : 0)) +
        ' filas';
      wrap.scrollTop = 0;
      fitTenRows();
      if (open) open.place();
    }

    function show(col, name, button) {
      close();
      var all = new Set(rows.flatMap(function (row) { return row.values[col]; }));
      // As in a spreadsheet, only the values left by the filters of the other columns
      var counts = new Map();
      rows.forEach(function (row) {
        if (passes(row, col)) {
          row.values[col].forEach(function (v) { counts.set(v, (counts.get(v) || 0) + 1); });
        }
      });
      var pop = document.createElement('div');
      pop.className = 'fpop';
      pop.setAttribute('role', 'dialog');
      pop.setAttribute('aria-label', 'Filtrar ' + name);
      var search = document.createElement('input');
      search.type = 'search';
      search.placeholder = 'Buscar…';
      search.setAttribute('aria-label', 'Buscar en ' + name);
      var list = document.createElement('div');
      list.className = 'flist';

      function option(text, note) {
        var label = document.createElement('label');
        var box = document.createElement('input');
        box.type = 'checkbox';
        var span = document.createElement('span');
        span.textContent = text;
        var small = document.createElement('small');
        small.textContent = note;
        label.append(box, span, small);
        return {label: label, box: box, value: text};
      }

      var options = sorted(Array.from(counts.keys())).map(function (value) {
        var item = option(value, counts.get(value));
        item.box.addEventListener('change', function () { pick([item], item.box.checked); });
        list.append(item.label);
        return item;
      });
      var every = option('Seleccionar todo', '');
      every.label.className = 'fall';
      every.box.addEventListener('change', function () { pick(visible(), every.box.checked); });

      function visible() {
        return options.filter(function (item) { return !item.label.hidden; });
      }

      function refresh() {
        options.forEach(function (item) {
          item.box.checked = !(col in chosen) || chosen[col].has(item.value);
        });
        var ticked = visible().filter(function (item) { return item.box.checked; }).length;
        every.box.checked = ticked > 0 && ticked === visible().length;
        every.box.indeterminate = ticked > 0 && ticked < visible().length;
      }

      function pick(items, on) {
        var set = chosen[col] || new Set(all);
        items.forEach(function (item) { if (on) set.add(item.value); else set.delete(item.value); });
        if (set.size === all.size) delete chosen[col]; else chosen[col] = set;
        refresh();
        apply();
      }

      search.addEventListener('input', function () {
        options.forEach(function (item) {
          item.label.hidden = !plain(item.value).includes(plain(search.value.trim()));
          item.label.style.display = item.label.hidden ? 'none' : '';
        });
        refresh();
      });
      pop.append(search, every.label, list);
      document.body.append(pop);
      open = {button: button, pop: pop, place: function () {
        var box = button.getBoundingClientRect();
        var left = Math.min(box.left, document.documentElement.clientWidth - pop.offsetWidth - 8);
        pop.style.left = Math.max(8, left) + window.scrollX + 'px';
        pop.style.top = box.bottom + 4 + window.scrollY + 'px';
      }};
      button.setAttribute('aria-expanded', 'true');
      refresh();
      open.place();
      search.focus({preventScroll: true});
    }

    heads.forEach(function (th, col) {
      var name = th.textContent.trim();
      if (name === '#') return;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'fbtn';
      button.textContent = '▾';
      button.title = 'Filtrar ' + name;
      button.setAttribute('aria-label', 'Filtrar ' + name);
      button.setAttribute('aria-haspopup', 'dialog');
      button.setAttribute('aria-expanded', 'false');
      button.addEventListener('click', function () {
        if (open && open.button === button) close(); else show(col, name, button);
      });
      buttons[col] = button;
      th.append(button);
    });
    wrap.addEventListener('scroll', function () { if (open) open.place(); });
    tables.push(apply);
    apply();
  }

  document.querySelectorAll('.tablewrap').forEach(setUp);
  boxes.forEach(function (box) {
    box.closest('.hide-ai').hidden = false;
    box.addEventListener('change', function () {
      close();
      hideAi = box.checked;
      boxes.forEach(function (other) { other.checked = hideAi; });
      tables.forEach(function (apply) { apply(); });
    });
  });
  fitTenRows();
  window.addEventListener('resize', function () { fitTenRows(); if (open) open.place(); });
  document.querySelectorAll('details.level').forEach(function (level) {
    level.addEventListener('toggle', function () { close(); fitTenRows(); });
  });
  document.addEventListener('mousedown', function (event) {
    if (open && !open.pop.contains(event.target) && event.target !== open.button) close();
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && open) { var button = open.button; close(); button.focus(); }
  });
})();
</script>"""
