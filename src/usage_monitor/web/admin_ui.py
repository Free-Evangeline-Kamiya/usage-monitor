"""Single-page administration interface."""


def get_admin_html() -> str:
    return """<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Usage Monitor 管理画面</title>
<style>
body{font:16px/1.6 system-ui;max-width:1100px;margin:auto;padding:1rem;background:#f4f6fa;color:#203044}
section{background:white;padding:1rem;margin:1rem 0;border-radius:8px;overflow:auto}
h2{margin:0 0 .7rem;font-size:1.2rem}
form{display:flex;flex-wrap:wrap;gap:.6rem;align-items:end;margin-bottom:1rem}
input,button,select{font:inherit;padding:.3rem}
input:not([type=checkbox]),select{display:block;width:10rem}
button{cursor:pointer;margin-right:.25rem}
table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{text-align:left;padding:.5rem;border-bottom:1px solid #ddd}
#status{color:#a12020}output{overflow-wrap:anywhere}
</style>
</head>
<body>
<h1>Usage Monitor</h1>
<section>
<form id="auth" autocomplete="off">
<label>管理トークン<input type="password" id="secret" required></label>
<button>保存</button><button type="button" id="clear">クリア</button>
<button type="button" id="reload">更新</button>
</form>
<div id="status" role="alert"></div>
</section>
<section><h2>現在の利用状況</h2><table id="snapshot"></table></section>
<section><h2>月間費用と月末見通し</h2><div id="period"></div><table id="costs"></table></section>
<section><h2>アカウント・契約</h2>
<form id="account">
<label>ID<input name="id" required></label>
<label>名称<input name="name" required></label>
<label>サービス種別<input name="service_type" required placeholder="subscription / api"></label>
<label>プロバイダーキー<input name="provider_key" required></label>
<label>請求通貨<input name="billing_currency" required value="JPY"></label>
<label>月額<input name="monthly_cost" type="number" step="any" min="0" value="0"></label>
<label>更新日<input name="renewal_day" type="number" min="1" max="31"></label>
<label>表示順<input name="display_order" type="number" value="0" required></label>
<label>Push 送信元ID<input name="push_source_id"></label>
<label><input type="checkbox" name="enabled" checked>有効</label>
<button>保存</button><button type="reset">新規入力</button>
</form>
<table id="accounts"></table></section>
<section><h2>API トークン</h2>
<form id="token">
<label>名称<input name="name" required></label>
<label>権限<input name="role" required placeholder="admin / read / push"></label>
<label>送信元ID<input name="source_id"></label>
<button>発行</button>
</form>
<div id="issued" hidden>今回のみ表示します。コピーしてください。<br>
<output id="plain"></output> <button id="hide">閉じる</button></div>
<table id="tokens"></table></section>
<section><h2>通知ルール</h2>
<form id="rule">
<label>ルールID<input name="id" required></label>
<label>アカウントID<input name="account_id" required></label>
<label>指標ID<input name="metric_id" required></label>
<label>条件<select name="rule_type">
<option value="quota_recovered">利用枠の回復</option>
<option value="low_balance">残高低下</option>
<option value="low_quota">利用枠低下</option>
</select></label>
<label>しきい値<input name="threshold" type="number" step="any"></label>
<label>再通知間隔（分）<input name="cooldown_minutes" type="number" min="0" value="60" required></label>
<label><input type="checkbox" name="enabled" checked>有効</label>
<button>追加</button>
</form>
<table id="rules"></table></section>
<script>
'use strict';
const $ = id => document.getElementById(id);
const accounts = '/api/v1/admin/accounts';
const tokens = '/api/v1/admin/tokens';
const rules = '/api/v1/admin/notification-rules';
const key = 'usage.admin';
const item = (path, id) => path + '/' + encodeURIComponent(id);

async function api(path, method='GET', data) {
  const token = sessionStorage.getItem(key);
  if (!token) throw new Error('管理トークンを保存してください');
  const headers = {Authorization: 'Bearer ' + token};
  if (data) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {method, headers, body: JSON.stringify(data), cache:'no-store'});
  if (!response.ok) throw new Error('HTTP ' + response.status);
  const body = await response.text();
  return body ? JSON.parse(body) : null;
}

async function run(action) {
  $('status').textContent = '';
  try { await action(); }
  catch (error) {
    $('status').textContent = /^HTTP [0-9]+$/.test(error.message) ? error.message :
      sessionStorage.getItem(key) ? '処理に失敗しました' : '管理トークンを保存してください';
  }
}

function button(label, action, disabled=false) {
  const b = document.createElement('button');
  b.textContent = label;
  b.disabled = disabled;
  b.onclick = () => run(action);
  return b;
}

function table(id, headings, rows) {
  const target = $(id);
  target.replaceChildren();
  for (const values of [headings, ...rows]) {
    const row = target.insertRow();
    for (const value of values) {
      const cell = document.createElement(values === headings ? 'th' : 'td');
      if (Array.isArray(value)) cell.append(...value);
      else cell.textContent = value ?? '—';
      row.append(cell);
    }
  }
  if (!rows.length) target.insertRow().insertCell().textContent = 'データなし';
}

function removeButton(path, id, label='削除') {
  return button(label, async () => {
    if (!confirm(id + ' を' + label + 'しますか？')) return;
    await api(item(path,id), 'DELETE');
    if (path === accounts && $('account').elements.namedItem('id').value === id) $('account').reset();
    await refresh();
  });
}

const account = $('account');
account.onreset = () => { account.elements.namedItem('id').readOnly = false; };
function edit(record) {
  for (const field of account.elements) {
    if (!field.name) continue;
    if (field.type === 'checkbox') field.checked = record.enabled;
    else field.value = record[field.name] ?? '';
  }
  account.elements.namedItem('id').readOnly = true;
  account.elements.namedItem('name').focus();
}

function showAccounts(list) {
  list.sort((a,b) => a.display_order - b.display_order);
  async function move(i,j) {
    const ids = list.map(a => a.id);
    [ids[i], ids[j]] = [ids[j], ids[i]];
    await api('/api/v1/admin/accounts/reorder', 'PUT', {ids});
    account.reset();
    await refresh();
  }
  table('accounts',['ID','名称','種別','月額','更新日','状態','操作'],list.map((a,i) =>
    [a.id,a.name,a.service_type,a.monthly_cost == null ? null : a.monthly_cost + ' ' + a.billing_currency,
     a.renewal_day,a.enabled ? '有効' : '無効',
     [button('↑',()=>move(i,i-1),i===0),button('↓',()=>move(i,i+1),i===list.length-1),
      button('編集',()=>edit(a)),removeButton(accounts,a.id)]]));
}

async function refresh() {
  await Promise.all([
    api('/api/v1/snapshot').then(data => {
      table('snapshot',['契約','指標','残量・残高など','取得日時','リセット日時'],
        data.accounts.flatMap(a => a.metrics.length ? a.metrics.map(m =>
          [a.name,m.label,m.value == null ? '未取得' : m.value + ' ' + (m.unit ?? ''),
           m.observed_at,m.resets_at]) : [[a.name,null,'未取得',null,null]]));
    }),
    api('/api/v1/costs/summary').then(data => {
      $('period').textContent = data.year + '年' + data.month + '月' + data.as_of_day + '日時点';
      table('costs',['通貨','固定費','変動費','合計','月末変動費予測','月末合計予測'],
        Object.entries(data.currencies).map(([unit,c]) =>
          [unit,c.fixed,c.variable,c.total,c.projected_variable,c.projected_total]));
    }),
    api(accounts).then(showAccounts),
    api(tokens).then(list => table('tokens',['ID','名称','権限','送信元','操作'],
      list.map(t => [t.id,t.name,t.role,t.source_id,removeButton(tokens,t.id,'失効')]))),
    api(rules).then(list => table('rules',['ID','契約','指標','条件','しきい値','間隔（分）','状態','操作'],
      list.map(r => [r.id,r.account_id,r.metric_id,r.rule_type,r.threshold,r.cooldown_minutes,
        r.enabled ? '有効' : '無効',removeButton(rules,r.id)])))
  ]);
}

function hideToken() {
  $('plain').textContent = '';
  $('issued').hidden = true;
}
$('hide').onclick = hideToken;
for (const [form,path] of [[account,accounts],[$('token'),tokens],[$('rule'),rules]]) {
  form.onsubmit = event => {
    event.preventDefault();
    run(async () => {
      const data = {};
      for (const field of form.elements) {
        if (!field.name) continue;
        data[field.name] = field.type === 'checkbox' ? field.checked : field.value || null;
        if (['renewal_day','display_order','cooldown_minutes'].includes(field.name) && field.value)
          data[field.name] = field.valueAsNumber;
      }
      const editing = form === account && form.elements.namedItem('id').readOnly;
      if (path === tokens) hideToken();
      const result = editing ? await api(item(path,data.id),'PUT',data) : await api(path,'POST',data);
      form.reset();
      if (path === tokens) {
        $('plain').textContent = result.token ?? result.plaintext ?? '平文を取得できませんでした';
        $('issued').hidden = false;
      }
      await refresh();
    });
  };
}
$('auth').onsubmit = event => {
  event.preventDefault();
  sessionStorage.setItem(key,$('secret').value.trim());
  location.reload();
};
$('clear').onclick = () => {
  sessionStorage.removeItem(key);
  location.reload();
};
$('reload').onclick = () => run(refresh);
if (sessionStorage.getItem(key)) run(refresh);
</script>
</body>
</html>"""
