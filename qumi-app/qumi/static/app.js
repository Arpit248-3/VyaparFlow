const $ = selector => document.querySelector(selector)
const all = selector => Array.from(document.querySelectorAll(selector))
const escape = value => String(value).replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[char])
const icon = name => `<svg aria-hidden="true"><use href="icons.svg#${name}"></use></svg>`
const money = paise => '₹' + (paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 2 })
const dateText = (day, options = {day:'numeric', month:'short'}) =>
  new Date(day + 'T12:00:00').toLocaleDateString('en-GB', options)
const unitName = unit => ({mg:'g', ul:'mL', piece:'pcs'})[unit]
const factor = unit => unit === 'piece' ? 1 : 1000
const quantity = (value, unit) => `${value / factor(unit)} ${unitName(unit)}`
const orderNo = id => '#' + String(id).padStart(4, '0')
const uuid = () => crypto.randomUUID()
let data, selected, page = 'desk', requestKey = uuid(), readController, activeModal
let items = []
let filter = 'all'

all('[data-icon]').forEach(el => el.outerHTML = icon(el.dataset.icon))

async function api(path, payload, method = 'POST', signal) {
  const response = await fetch('/api/' + path, {
    method: payload ? method : 'GET', signal,
    headers: {'Content-Type':'application/json', 'X-Qumi':'1'},
    body: payload && JSON.stringify(payload)
  })
  if (!response.ok) {
    const result = await response.json().catch(() => ({}))
    const error = new Error(result.detail?.message || result.detail || 'Could not save. Check availability and retry.')
    error.plan = result.detail?.plan
    throw error
  }
  return response.json()
}

function showError(error) {
  $('#status').textContent = error.message
  $('#status').scrollIntoView({block:'nearest'})
}

function modal(title, contents, label, onSubmit, cancel = 'Back') {
  $('#dialog-title').textContent = title
  $('#body').innerHTML = contents
  $('#problem').textContent = ''
  $('#save').textContent = label
  $('#save').disabled = false
  $('#save').hidden = !label
  $('#back').textContent = cancel
  activeModal = onSubmit
  if (!$('#dialog').open) $('#dialog').showModal()
}

$('#close').onclick = $('#back').onclick = () => $('#dialog').close()
$('#modal-form').onsubmit = async event => {
  event.preventDefault()
  if (!activeModal || $('#save').disabled) return
  $('#save').disabled = true
  $('#problem').textContent = ''
  try {
    await activeModal()
  } catch (error) {
    $('#problem').textContent = error.message
  } finally {
    $('#save').disabled = false
  }
}

let editing = null, activeMessage = null
const locked = order => order.status !== 'confirmed' || order.work.some(task => task.complete)
const orderLabel = order => orderNo(order.id)+' · '+order.name+' · '+dateText(order.pickup_date)+' · '+
  order.items.map(line => line.quantity+' × '+line.name).join(', ')
const settlementText = order => order.refund_due_paise ? 'Refund '+money(order.refund_due_paise) :
  order.collect_paise ? 'Collect '+money(order.collect_paise) : 'No additional payment due'
const bookingDish = id => {
  const line = editing?.items.find(item=>item.dish_id === id)
  return line ? {...dishById(id), name:line.name, price_paise:line.price_paise, time_units:line.time_units} : dishById(id)
}

async function refreshInbox() {
  const messages = await api('inbox')
  $('#pending-count').textContent = '('+messages.length+')'
  $('#requests').innerHTML = messages.map(m => `<div class="row">
    <p><strong>${escape(m.customer_ref)}</strong> · ${escape(m.proposal.summary_en)}</p>
    <button class="link" data-review="${m.id}">Review</button>
    <button class="link" data-dismiss="${m.id}">Dismiss</button></div>`).join('') || '<p>No pending messages.</p>'
  all('[data-review]').forEach(button => button.onclick = () =>
    findOrders(messages.find(m=>m.id === Number(button.dataset.review))).catch(showError))
  all('[data-dismiss]').forEach(button => button.onclick = () =>
    modal('Dismiss suggestion','<p>Remove this message from the review list?</p>','Dismiss',async () => {
      await api('inbox/'+button.dataset.dismiss+'/dismiss',{})
      if (activeMessage?.id === Number(button.dataset.dismiss)) clearDraft()
      $('#dialog').close()
      await refreshInbox()
    }))
}
$('#reload-inbox').onclick = () => refreshInbox().catch(showError)
$('#lookup').onclick = () => findOrders().catch(showError)

async function findOrders(message = null) {
  const phone = $('#phone').value.trim()
  if (!message && !phone) return $('#phone').focus()
  const identity = message ? {inbox_id:message.id} : {phone}
  const result = await api('orders/lookup', identity)
  const p = message?.proposal
  const intent = p?.intent || 'change'
  modal('Review request · '+result.customer_ref, `
    ${p ? `<p>${escape(p.summary_en)}</p>${p.question ? `<div class="warn">${escape(p.question)}</div>` : ''}` : ''}
    ${p?.order_id ? `<p>Suggested order · ${orderNo(p.order_id)}. Check the customer's order below.</p>` : ''}
    ${message ? '<label class="switch"><input type="checkbox" id="manual-draft">Enter details manually instead</label>' : ''}
    <label>Action<select id="intent">
      ${option('create','New order',intent)}${option('change','Edit order',intent)}
      ${option('cancel','Cancel order',intent)}${option('clarify','Ask customer first',intent)}
    </select></label>
    <label id="target-label">Customer order<select id="target">
      <option value="">Choose an order</option>
      ${result.orders.map(o=>option(o.id,orderLabel(o)+(locked(o) ? ' · Locked' : ''),null)).join('')}
    </select></label>
    ${result.orders.length ? '' : '<p>No open orders for this customer.</p>'}`,
    'Continue', async () => {
      const action = $('#intent').value
      if (action === 'clarify') return $('#dialog').close()
      const order = result.orders.find(o=>o.id === Number($('#target').value))
      if (action !== 'create') {
        if (!order) throw new Error('Select the order the customer means.')
        if (locked(order)) throw new Error(orderLabel(order)+' cannot be changed or cancelled now. Place a new order.')
      }
      let draft = null
      if (message && action === p.intent && !$('#manual-draft').checked) {
        draft = await api('inbox/'+message.id+'/draft',
          action === 'create' ? {} : {order_id:order.id,revision:order.revision})
      }
      if (action === 'cancel') {
        return modal('Cancel '+orderNo(order.id)+'?', `<p>${escape(orderLabel(order))}</p>
          <p>Release all held stock and capacity. Captured less refunded · ${money(order.paid_paise-order.refunded_paise)}</p>`,
          'Done · Cancel order', async () => {
            const saved = await api('orders/'+order.id+'/stage',{...identity,revision:order.revision,action:'cancel'})
            $('#dialog').close()
            clearDraft()
            await refresh()
            $('#status').textContent = orderLabel(saved)+' cancelled · '+settlementText(saved)
          })
      }
      $('#dialog').close()
      loadDraft(action === 'change' ? order : null, message, phone, draft)
    })
  $('#intent').onchange = () => {
    $('#target-label').hidden = ['create','clarify'].includes($('#intent').value)
  }
  $('#intent').onchange()
}

function loadDraft(order,message,phone,p) {
  clearDraft()
  editing = order
  activeMessage = message
  $('#inbox').open = false
  $('#phone').value = message ? '' : phone
  $('#phone').required = !message
  $('#phone').placeholder = message ? 'Sender '+message.customer_ref : '+91 98765 43210'
  $('#source-details').hidden = !!message
  $('#lookup').hidden = !!message
  $('#name').value = p?.name || order?.name || ''
  $('#notes').value = p?.notes ?? order?.notes ?? ''
  $('#message').value = message?.proposal.summary_en || ''
  $('#extract').hidden = !!order || !!message
  $('#example').hidden = !!order || !!message
  $('#editing').hidden = !order && !message
  $('#editing').textContent = order ? 'Editing '+orderLabel(order)+' · '+money(order.total_paise) : 'New order · Review the extracted details'
  const requested = p?.pickup_date ?? order?.pickup_date
  selected = data.schedule.some(day=>day.date === requested) ? requested : null
  const warnings = []
  if (requested && !selected) warnings.push('Choose a pickup date in the booking window.')
  items = (p?.items || order?.items || []).map(({dish_id,quantity})=>({dish_id,quantity}))
  renderDays()
  const slot = p ? p.slot_id : order?.work.find(t=>t.slot_id)?.slot_id
  if (slot && daySlots().some(s=>s.id === slot)) $('#window').value = slot
  else if (slot) warnings.push('Review the requested finishing slot.')
  $('#suggestion').textContent = warnings.join(' ')
  renderLines()
}

async function refresh() {
  data = await api('desk')
  $('#inbox').hidden = $('#lookup').hidden = !data.inbox_enabled
  if (data.inbox_enabled) {
    $('#lookup').hidden = !!activeMessage
    await refreshInbox()
  }
  // An already running server may still have the earlier API until restart.
  const legacy = data.slots === undefined
  data.slots ??= []
  data.deliveries ??= []
  $('#edit-slots').hidden = legacy
  data.legacy = legacy
  if (selected === undefined) selected = data.schedule[0].date
  if (!data.schedule.some(day => day.date === selected)) selected = null
  $('#shop span').textContent = data.name
  $('#today').textContent = dateText(data.schedule[0].date, {weekday:'long',day:'numeric',month:'long',year:'numeric'}) + ' · India'
  $('#status').textContent = legacy ? 'Restart Qumi to enable payments, deliveries and finishing slots.' : data.shortfall || ''
  renderDays()
  renderLines()
  renderPage()
}

function renderPage() {
  all('main > section').forEach(el => el.hidden = el.id !== page)
  all('nav button').forEach(el => el.classList.toggle('active', el.dataset.page === page))
  if (page === 'inventory') renderInventory()
  if (page === 'menu') renderMenu()
  if (page === 'orders') renderOrders()
}

all('nav button').forEach(button => button.onclick = () => {
  page = button.dataset.page
  if (data) renderPage()
  refresh().catch(showError)
})

const hours = slot => slot.start_hour == null ? '' : ` · ${slot.start_hour}:00–${slot.end_hour}:00`
const daySlots = () => data.slots.filter(slot => slot.production_date === selected)
function renderDays() {
  const windows = daySlots()
  const current = Number($('#window').value)
  $('#window-label').hidden = !windows.length
  $('#window').innerHTML = '<option value="">First available slot</option>' +
    windows.map(slot => option(slot.id, hours(slot).slice(3) + ' · ' + slot.free + ' free',current)).join('')
  $('#days').innerHTML = data.schedule.map((day, index) => {
    const name = index === 0 ? 'Today' : dateText(day.date, { weekday:'short' })
    const percent = day.limit ? Math.max(0, day.free) / day.limit * 100 : 0
    return `<button type="button" data-day="${day.date}" aria-pressed="${day.date === selected}"
      class="slot ${day.date === selected ? 'chosen' : ''} ${percent < 26 ? 'low' : ''}">
      <span>${name} ${dateText(day.date,{day:'numeric'})}</span>
      <div class="track"><b style="width:${percent}%"></b></div>
      <small>${day.free} / ${day.limit} free</small></button>`
  }).join('')
  const week = data.schedule.find(day => day.date === selected)
  $('#week-summary').textContent = week ? `Week of ${dateText(week.week_start)} · ${week.week_free} / ${week.week_limit} units free` : ''
  $('#date-label').textContent = selected ? dateText(selected,{weekday:'short',day:'numeric',month:'short'}) : 'Select a date'
}

function selectDay(day) {
  stopReading()
  selected = day
  renderDays()
  renderLive()
}
$('#days').onclick = event => {
  const button = event.target.closest('[data-day]')
  if (button) selectDay(button.dataset.day)
}

const dishById = id => data.dishes.find(dish => dish.id === id)
const stockById = id => data.inventory.find(stock => stock.id === id)
const option = (id, name, chosen) => `<option value="${id}" ${id === chosen ? 'selected' : ''}>${escape(name)}</option>`

function renderLines() {
  if (!items.length) items.push({dish_id:0, quantity:1})
  $('#lines').innerHTML = items.map((line,i) => `
    <div class="line" data-index="${i}">
      <select aria-label="Dish ${i+1}" required>
        <option value="">Choose a dish</option>
        ${data.dishes.map(dish => option(dish.id,bookingDish(dish.id).name,line.dish_id)).join('')}
      </select>
      <div class="stepper">
        <button type="button" aria-label="Decrease quantity" data-step="-1">${icon('minus')}</button>
        <input type="number" min="1" max="999" required aria-label="Quantity ${i+1}" value="${line.quantity}">
        <button type="button" aria-label="Increase quantity" data-step="1">${icon('plus')}</button>
      </div>
      <span class="amount"></span>
      <button type="button" class="icon" data-remove aria-label="Remove dish">${icon('x')}</button>
    </div>`).join('')
  $('#add').disabled = items.length >= data.dishes.length
  renderLive()
}

$('#add').onclick = () => {
  items.push({dish_id:0, quantity:1})
  renderLines()
  all('#lines select').at(-1).focus()
}
$('#lines').oninput = event => {
  const line = items[event.target.closest('.line').dataset.index]
  if (event.target.tagName === 'SELECT') line.dish_id = Number(event.target.value)
  else line.quantity = Number(event.target.value)
  renderLive()
}
$('#lines').onclick = event => {
  const button = event.target.closest('button')
  if (!button) return
  const index = Number(button.closest('.line').dataset.index)
  if (button.hasAttribute('data-remove')) items.splice(index,1)
  else items[index].quantity = Math.max(1, Math.min(999,items[index].quantity + Number(button.dataset.step)))
  renderLines()
}

function renderLive() {
  let total = 0, units = 0
  const needs = new Map()
  items.forEach((line, i) => {
    const dish = dishById(line.dish_id)
    const booked = editing?.items.find(item=>item.dish_id === line.dish_id)
    let remaining = line.quantity, price = 0
    for (const batch of booked?.batches || []) {
      const kept = Math.min(remaining,batch.quantity)
      price += kept * batch.price_paise
      units += kept * batch.time_units
      remaining -= kept
    }
    if (dish) price += dish.price_paise * remaining
    all('#lines .amount')[i].textContent = dish ? money(price) : '—'
    if (!dish) return
    total += price
    units += remaining * dish.time_units
    for (const part of dish.recipe) {
      needs.set(part.ingredient_id, (needs.get(part.ingredient_id) || 0) + part.amount * line.quantity)
    }
  })
  $('#total').textContent = money(total)
  const alerts = []
  let shortages = 0
  for (const [id, need] of needs) {
    const row = stockById(id)
    if (!editing && !data.allow_expected_deliveries && need > row.free) {
      shortages++
      alerts.push(`Restock ${quantity(need - row.free, row.unit)} of ${escape(row.name)}.`)
    }
  }
  $('#live').innerHTML = !total ? '' : `<div class="stats">
    <span>${icon('clock-3')}${units} time units</span>
    <span>${icon('boxes')}${editing || data.allow_expected_deliveries ? 'Review to check dated supply' : shortages ? 'Stock short' : 'Ingredients available'}</span></div>
    ${alerts.length ? `<div class="warn">${alerts.join('<br>')}</div>` : ''}`
}

function stopReading() {
  if (readController) $('#method').textContent = ''
  readController?.abort()
  readController = null
  $('#extract').innerHTML = icon('sparkles') + 'Read message'
}

function clearDraft() {
  editing = activeMessage = null
  $('#editing').hidden = true
  $('#phone').required = true
  $('#phone').placeholder = '+91 98765 43210'
  $('#extract').hidden = $('#example').hidden = $('#source-details').hidden = false
  $('#lookup').hidden = !data.inbox_enabled
  stopReading()
  $('#draft').reset()
  $('#window').value = ''
  $('#source').closest('details').open = false
  requestKey = uuid()
  selected = data.schedule[0].date
  items = []
  $('#method').textContent = $('#suggestion').textContent = $('#status').textContent = ''
  renderDays()
  renderLines()
}
$('#reset').onclick = clearDraft
$('#example').onclick = () => {
  stopReading()
  $('#message').value = 'Hi! Can I get 1 chocolate truffle cake and 2 brownies for tomorrow?'
  $('#name').value ||= 'Mira'
  $('#phone').value ||= '+1 202 555 0136'
  $('#suggestion').textContent = 'Example message. Review the draft before saving a real order.'
}

$('#extract').onclick = async () => {
  if (readController) return stopReading()
  if (!$('#message').value.trim()) return $('#message').focus()
  const controller = new AbortController()
  readController = controller
  $('#extract').textContent = 'Reading… Cancel'
  $('#suggestion').textContent = ''
  try {
    const result = await api('interpret',{text:$('#message').value},'POST',controller.signal)
    if (controller !== readController) return
    items = result.items
    selected = result.pickup_date
    $('#method').textContent = result.method
    $('#suggestion').textContent = result.question || ''
    renderDays()
    renderLines()
  } catch (error) {
    if (error.name !== 'AbortError') showError(error)
  } finally {
    if (controller === readController) {
      readController = null
      stopReading()
    }
  }
}
$('#draft').oninput = () => {
  if (readController) {
    stopReading()
    $('#method').textContent = ''
  }
}

function receipt(result) {
  const record = result.order
  const line = record.items.map(item => item.quantity + ' × ' + item.name).join(', ')
  const reply = `Hi ${record.name}, your order ${orderNo(record.id)} is ${record.status} for ${dateText(record.pickup_date)}. ${line}. Total ${money(record.total_paise)}.`
  const updated = record.revision > 1
  const adjustment = updated ? ' '+settlementText(record)+'.' : ''
  modal(result.replayed ? 'Order already saved' : updated ? 'Order updated' : 'Order confirmed',
    `<div class="notice">${orderNo(record.id)} · ${escape(record.name)} · ${money(record.total_paise)} · ${escape(record.customer_ref)}${escape(adjustment)}</div>
    <label>Customer reply<textarea id="reply" rows="4">${escape(reply + (updated && record.collect_paise ? ' Please pay '+money(record.collect_paise)+' more.' : updated && record.refund_due_paise ? ' A refund of '+money(record.refund_due_paise)+' is due.' : ''))}</textarea></label>
    <button id="copy" type="button" class="link">${icon('copy')}Copy reply for WhatsApp</button>`,
    'View orders', async () => {
      $('#dialog').close()
      page = 'orders'
      filter = 'all'
      renderPage()
    },'Close')
  $('#copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText($('#reply').value)
      $('#copy').textContent = 'Copied'
    } catch {
      $('#reply').select()
      $('#copy').textContent = 'Select and copy the text'
    }
  }
}

function review(plan, basket) {
  if (plan.order) {
    clearDraft()
    receipt(plan)
    return
  }
  const matching = plan.duplicate
  const blocked = !plan.available
  const title = blocked ? 'Order blocked' : matching ? 'Possible duplicate' : 'Review order'
  const lines = plan.items.flatMap(line => (line.batches || [line]).map(batch =>
    `${batch.quantity} × ${escape(batch.name || line.dish_name)} at ${money(batch.price_paise)} · ${batch.time_units} units each`
  )).join('<br>')
  const duplicate = matching ? `<div class="warn">Order ${orderNo(matching.id)} already has these dishes, quantities, customer and date.
    ${blocked ? '' : '<label class="switch"><input id="repeat" type="checkbox" required>Customer requested a separate order</label>'}</div>` : ''
  const details = plan.ingredients.map(row =>
    `<div class="row ${row.missing ? 'short' : ''}"><span>${escape(row.name)}</span>
      <span>${quantity(row.required,row.unit)} · ${row.missing ? 'restock '+quantity(row.missing,row.unit) : quantity(row.free-row.required,row.unit)+' left'}</span></div>`
  ).join('')
  const time = blocked && plan.reason ? `<div class="warn">${escape(plan.reason)}</div>` : ''
  const alternatives = blocked && plan.other_dates.length
    ? `<p>Available pickup dates · ${plan.other_dates.map(day => dateText(day)).join(', ')}</p>` : ''
  const work = plan.work.length ? `<div class="breakdown"><h3>Production schedule</h3>
    ${plan.work.map(task => `<div class="row"><span>${dateText(task.production_date)}${hours(task)} ·
       ${escape(plan.items.find(item => item.dish_id === task.dish_id).dish_name)} · ${task.stage === 'prep' ? 'Prep' : 'Finish'}</span>
       <span>${task.units} units</span></div>`).join('')}</div>` : ''
  modal(title, `<div class="summary"><strong>${escape(basket.name)} · ${dateText(basket.pickup_date)} · ${money(plan.total_paise)}</strong>
     <div>${lines}</div><span>${escape(basket.notes)}</span>
     <div>${plan.time_units} time units · ${escape(plan.customer_ref)}</div></div>
     ${plan.known_name && plan.known_name !== basket.name ? `<div class="warn">Phone previously saved as ${escape(plan.known_name)}. Check the customer details.</div>` : ''}
     ${plan.order_id ? `<p>${orderNo(plan.order_id)} · ${money(plan.previous_total_paise)} → ${money(plan.total_paise)} · ${settlementText(plan)}</p>` : ''}
     ${duplicate}${time}${alternatives}${work}
     <div class="breakdown"><h3>Ingredients to reserve</h3>${details}</div>`,
    blocked ? '' : plan.order_id ? 'Done · Update order' : matching ? 'Confirm separate order' : 'Done · Confirm order', blocked ? null : async () => {
      let result
      try {
        result = await api(plan.order_id ? 'orders/'+plan.order_id : 'orders',
          {...basket,quote:plan.quote,repeat_of:matching?.id || null},plan.order_id ? 'PUT' : 'POST')
      } catch (error) {
        if (error.plan) return review(error.plan,basket)
        throw error
      }
      clearDraft()
      receipt(result)
      refresh().catch(showError)
    })
}

$('#draft').onsubmit = async event => {
  event.preventDefault()
  stopReading()
  if (!selected) return showError(new Error('Choose a pickup date to continue.'))
  const basket = {
    name:$('#name').value.trim(), phone:$('#phone').value.trim() || undefined, inbox_id:activeMessage?.id, revision:editing?.revision, source_id:$('#source').value.trim(),
    slot_id:Number($('#window').value) || undefined,
    notes:$('#notes').value.trim(), pickup_date:selected, items:structuredClone(items), request_key:requestKey
  }
  $('#check').disabled = true
  try {
    review(await api(editing ? 'orders/'+editing.id+'/preview' : 'preview',basket),basket)
  } catch (error) {
    showError(error)
  } finally {
    $('#check').disabled = false
  }
}

async function save(path, payload, method = 'POST') {
  await api(path, payload, method)
  $('#dialog').close()
  await refresh().catch(showError)
}

$('#shop').onclick = () => {
  modal('Shop settings', `<label>Business name<input id="shop-name" required maxlength="80" value="${escape(data.name)}"></label>
    <label>Default time units per day<input type="number" min="0" max="10000" id="default" value="${data.default_capacity}" required></label>
    <label class="switch" ${data.legacy ? 'hidden' : ''}><input id="expected" type="checkbox" ${data.allow_expected_deliveries ? 'checked' : ''}>Count scheduled deliveries from their expected date</label>
    <p>Physical stock is still required to complete work. Custom daily limits take priority. Days follow India time.</p>`,
    'Save settings', () => save('shop',{allow_expected_deliveries:data.legacy ? undefined : $('#expected').checked,name:$('#shop-name').value,default_capacity:Number($('#default').value)},'PUT'))
}

$('#limit').onclick = () => {
  const day = data.schedule.find(d => d.date === selected)
  if (!day) return showError(new Error('Select a pickup date first.'))
  modal('Capacity for '+dateText(selected), `<label>Time units for the day
    <input type="number" required min="${day.used}" max="10000" id="units" value="${day.limit}"></label>
    <p>${day.used} units already booked. Set a limit of zero to close an empty day.</p>`,
    'Save limit', () => save('capacity/'+day.date,{units:Number($('#units').value)},'PUT'))
}

$('#week-limit').onclick = () => {
  const day = data.schedule.find(slot => slot.date === selected)
  if (!day) return showError(new Error('Select a pickup date first.'))
  modal('Week of '+dateText(day.week_start), `<label>Time units for the week
    <input type="number" required min="${day.week_used}" max="70000" id="weekly-units" value="${day.week_limit}"></label>
    <p>${day.week_used} units already booked. The week runs Monday through Sunday.</p>`,
    'Save limit', () => save('weekly-capacity/'+day.week_start,{units:Number($('#weekly-units').value)},'PUT'))
}

function renderOrders() {
  const rows = data.orders.filter(order => filter === 'all' || filter === order.status)
  const names = {prepare:'Complete production',fulfil:'Mark fulfilled',cancel:'Cancel order'}
  $('#orders').innerHTML = `<div class="heading"><div><h1>Orders</h1><p>Upcoming pickups and unfinished orders</p></div>
    <select id="filter" aria-label="Filter orders">${['all','confirmed','prepared','fulfilled','cancelled'].map(
      value => option(value, value === 'all' ? 'All stages' : value[0].toUpperCase() + value.slice(1),filter)).join('')}</select></div>
    <div class="list">${rows.map(order => {
      const nextDay = order.work.find(task => !task.complete)?.date
      const started = order.work.some(task => task.complete)
      const actions = order.status === 'confirmed' ? [
        ...(nextDay && nextDay <= data.schedule[0].date ? ['prepare'] : []),
        ...(!started ? ['cancel'] : [])
      ] : order.status === 'prepared' ? ['fulfil'] : []
      return `<article class="card order">
        <div class="row"><h3>${orderNo(order.id)} · ${escape(order.name)}</h3><span class="pill ${order.status}">${order.status}</span></div>
        <p>${dateText(order.pickup_date)} · ${order.time_units} time units · Customer ${order.customer_ref}
        ${order.repeat_of ? ' · Repeat of '+orderNo(order.repeat_of) : ''}</p>
        <div class="row"><p>${order.items.map(line => line.quantity+' × '+escape(line.name)).join(', ')}</p><strong>${money(order.total_paise)}</strong></div>
        ${data.legacy ? '' : `<p>Paid ${money(order.paid_paise)} · Pending ${money(order.pending_paise)} · Refunded ${money(order.refunded_paise)} · Due ${money(order.balance_due_paise)}</p>`}
        ${order.refund_due_paise ? `<div class="warn">Refund due · ${money(order.refund_due_paise)}</div>` : ''}
        ${order.notes ? `<p>${escape(order.notes)}</p>` : ''}
        <div class="breakdown">${order.work.map(task =>
          `<p>${dateText(task.date)}${hours(task)} · ${escape(order.items.find(item => item.dish_id === task.dish_id).name)} ·
          ${task.stage === 'prep' ? 'Prep' : 'Finish'} · ${task.units} units ${task.complete ? '· Done' : ''}</p>`
        ).join('')}</div>
        <div class="actions">
          ${order.status !== 'cancelled' && (order.collect_paise ?? (order.total_paise - order.paid_paise - order.pending_paise)) > 0 ?
            `<button class="link" data-id="${order.id}" data-action="payment">Record payment</button>` : ''}
          ${!started && order.payments?.some(p => p.refundable_paise) ?
            `<button class="link" data-id="${order.id}" data-action="refund">Record refund</button>` : ''}
          ${actions.map(action => `<button data-action="${action}" data-id="${order.id}" class="${action === 'cancel' ? 'danger' : 'secondary'}">${names[action]}</button>`).join('')}
          <button class="link" data-action="reply" data-id="${order.id}">${icon('copy')}Customer reply</button>
        </div></article>`
    }).join('') || '<div class="card">No orders here yet.</div>'}</div>`
  $('#filter').onchange = event => {
    filter = event.target.value
    renderOrders()
  }
  all('#orders [data-action]').forEach(button => button.onclick = () => {
    const action = button.dataset.action
    const order = data.orders.find(row => row.id === Number(button.dataset.id))
    if (action === 'payment' || action === 'refund') return recordMoney(order,action)
    if (action === 'reply') return receipt({order,replayed:true})
    const production_date = action === 'prepare' ? order.work.find(task => !task.complete)?.date : undefined
    const explanation = {
      prepare:'Mark the scheduled work for '+dateText(production_date || order.pickup_date)+' complete and record its ingredients as used?',
      fulfil:'Confirm the order was handed to the customer. Stock was consumed at preparation.',
      cancel:'Release all ingredient holds and time units for this order?'
    }
    modal(names[action]+' '+orderNo(order.id), `<p>${explanation[action]}</p>`,names[action],
      () => save('orders/'+order.id+'/stage',{action,production_date,revision:order.revision}))
  })
}

// Convert decimal text into integer base units, rejecting excess precision.
function scaled(value, places) {
  const [whole, decimals=''] = value.trim().split('.')
  if (!/^\d+(\.\d+)?$/.test(value) || decimals.length > places) {
    throw new Error(places ? 'Enter a quantity with up to '+places+' decimal places.' : 'Pieces must be whole numbers.')
  }
  const result = Number(whole + decimals.padEnd(places,'0'))
  if (!Number.isSafeInteger(result)) throw new Error('Quantity is too large.')
  return result
}
const baseAmount = (value,unit) => scaled(value,unit === 'piece' ? 0 : 3)

function renderInventory() {
  const rows = data.inventory
  $('#inventory').innerHTML = `<div class="heading"><div><h1>Inventory</h1>
      <p>Free stock equals physical stock minus all open holds.</p></div>
      <button class="primary" id="new-stock">${icon('plus')}Add ingredient</button></div>
    <div class="card table-card"><table>
      <thead><tr><th>Ingredient</th><th>On hand</th><th>Reserved</th><th>Free to use</th><th>Adjust stock</th></tr></thead>
      <tbody>${rows.map(row => `<tr><td>${escape(row.name)}</td><td>${quantity(row.on_hand,row.unit)}</td>
        <td>${quantity(row.held,row.unit)}</td><td class="${row.free <= 0 ? 'short' : ''}"><strong>${quantity(row.free,row.unit)}</strong></td>
        <td><button data-stock="${row.id}" class="link">${icon('plus')}Adjust</button></td></tr>`).join('')}</tbody>
    </table></div>
    <div class="row subhead"><h2>Supplier deliveries</h2><button class="link" id="schedule-delivery">Schedule delivery</button></div>
    <div id="deliveries" class="list"></div>
    <h2 class="subhead">Reserved by production date</h2>
    <div class="card table-card"><table>
      <thead><tr><th>Ingredient</th><th>Overdue</th>${data.schedule.map(day=>`<th>${dateText(day.date)}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(row=>`<tr><td>${escape(row.name)} (${unitName(row.unit)})</td>
        ${[row.overdue,...row.days].map(count=>`<td>${count ? count/factor(row.unit) : '—'}</td>`).join('')}</tr>`).join('')}</tbody>
    </table></div>`
  $('#schedule-delivery').closest('.subhead').hidden = data.legacy
  if (!data.legacy) renderDeliveries()
  $('#new-stock').onclick = () => {
    modal('New ingredient', `<label>Ingredient name<input required maxlength="80" id="ingredient-name"></label>
      <div class="pair"><label>Measure in<select id="unit"><option value="mg">Grams (g)</option>
      <option value="ul">Millilitres (mL)</option><option value="piece">Pieces</option></select></label>
      <label>Opening stock<input required id="opening" inputmode="decimal" value="0"></label></div>
      <p>All recipes will use this unit for this ingredient.</p>`,'Add ingredient',() => save('ingredients',{
        name:$('#ingredient-name').value,unit:$('#unit').value,on_hand:baseAmount($('#opening').value,$('#unit').value)
      }))
  }
  all('[data-stock]').forEach(button => button.onclick = () => {
    const stock = stockById(Number(button.dataset.stock))
    const key = uuid()
    modal('Adjust '+stock.name, `<p>${quantity(stock.on_hand,stock.unit)} on hand · ${quantity(stock.held,stock.unit)} reserved</p>
      <div class="pair"><label>Change<select id="direction"><option value="1">Restock</option><option value="-1">Remove</option></select></label>
      <label>Amount (${unitName(stock.unit)})<input required id="change" inputmode="decimal"></label></div>
      <label>Reason<input id="reason" required maxlength="120" value="Stock count"></label>`,
      'Update stock', () => save('inventory/adjust',{
        ingredient_id:stock.id,amount:baseAmount($('#change').value,stock.unit)*Number($('#direction').value),
        reason:$('#reason').value,request_key:key
      }))
  })
}

$('#edit-slots').onclick = () => {
  if (!selected) return showError(new Error('Select a production date first.'))
  const slots = daySlots()
  modal('Finishing slots · '+dateText(selected), `
    <p>Use whole hours in India time. Each order needs one slot for all finishing work. Prep keeps its daily schedule.</p>
    ${slots.map(s => `<button type="button" class="link" data-window="${s.id}">Edit${hours(s)} · ${s.used} of ${s.units} booked</button>`).join('')}
    <div class="pair">
      <label>Start hour<input id="from-hour" type="number" required min="0" max="23" value="9"></label>
      <label>End hour<input id="to-hour" type="number" required min="1" max="24" value="12"></label>
    </div>
    <label>Finishing units<input id="slot-units" type="number" required min="0" max="10000" value="6"></label>
    <p>Matching hours update an existing slot. Zero closes that slot.</p>`,
    'Save slot', () => save('capacity-slots', {
      production_date:selected, start_hour:Number($('#from-hour').value),
      end_hour:Number($('#to-hour').value), units:Number($('#slot-units').value)
    }, 'PUT'))
  all('[data-window]').forEach(button => button.onclick = () => {
    const slot = slots.find(s => s.id === Number(button.dataset.window))
    $('#from-hour').value = slot.start_hour
    $('#to-hour').value = slot.end_hour
    $('#slot-units').value = slot.units
  })
}

function recordMoney(order, action) {
  const refund = action === 'refund'
  const key = uuid()
  const refundable = order.payments.filter(p => p.refundable_paise)
  const refundAmount = row => Math.min(row.refundable_paise, order.refund_due_paise || row.refundable_paise)
  const amount = refund ? refundAmount(refundable[0]) : (order.collect_paise ?? order.total_paise - order.paid_paise - order.pending_paise)
  modal((refund ? 'Record refund ' : 'Record payment ')+orderNo(order.id), `
    <p>Record money already ${refund ? 'returned to the customer' : 'received'}. Qumi does not transfer funds.</p>
    ${refund ? `<label>Payment<select id="original-payment">${refundable.map(p =>
      option(p.id, '#'+p.id+' · '+p.provider+' · '+money(p.refundable_paise)+' refundable')).join('')}</select></label>
      <label>Reason<input id="refund-reason" maxlength="180" required></label>` : ''}
    <label>Amount (₹)<input id="money-amount" inputmode="decimal" required value="${amount/100}"></label>
    <label>Transaction reference (optional)<input id="txn" maxlength="180"></label>`,
    'Record '+action, () => {
      const fields = {request_key:key, amount_paise:scaled($('#money-amount').value,2)}
      const ref = $('#txn').value.trim() || null
      if (refund) return save('payments/'+$('#original-payment').value+'/refunds',{
        ...fields, reason:$('#refund-reason').value, provider_refund_ref:ref,status:'processed'
      })
      return save('orders/'+order.id+'/payments',{...fields,provider_txn_ref:ref})
    })
  if (refund) $('#original-payment').onchange = event => {
    $('#money-amount').value = refundAmount(refundable.find(p=>p.id === Number(event.target.value)))/100
  }
}

function renderDeliveries() {
  $('#deliveries').innerHTML = data.deliveries.map(d => `<article class="card order">
    <div class="row"><h3>#${d.id} · ${escape(d.supplier_name)}</h3><span class="pill">${d.status}</span></div>
    <p>Expected ${d.expected_date} · ${d.lines.map(line => {
      const stock = stockById(line.ingredient_id)
      const received = line.received_amount == null ? '' : ' → '+quantity(line.received_amount,stock.unit)+' received'
      return escape(stock.name)+' '+quantity(line.expected_amount,stock.unit)+received
    }).join(', ')}</p>
    ${d.status === 'scheduled' ? `<div class="actions">
      <button class="secondary" data-receive="${d.id}">Receive stock</button>
      <button class="danger" data-cancel-delivery="${d.id}">Cancel delivery</button></div>` : ''}
    </article>`).join('') || '<p>No deliveries scheduled.</p>'
  $('#schedule-delivery').onclick = () => editDelivery()
  all('[data-receive]').forEach(button => button.onclick = () =>
    editDelivery(data.deliveries.find(d => d.id === Number(button.dataset.receive))))
  all('[data-cancel-delivery]').forEach(button => button.onclick = () => {
    const id = button.dataset.cancelDelivery
    modal('Cancel delivery #'+id,'<p>Remove this supply from the booking forecast?</p>','Cancel delivery',
      () => save('deliveries/'+id+'/cancel',{}))
  })
}

function editDelivery(delivery) {
  const key = uuid()
  const lines = delivery?.lines || data.inventory.map(row=>({ingredient_id:row.id}))
  modal(delivery ? 'Receive delivery #'+delivery.id : 'Schedule delivery', `
    ${delivery ? '<p>Confirm actual amounts. Enter zero for anything missing.</p>' :
      `<label>Supplier<input id="supplier" maxlength="80" required></label>
       <label>Expected date<input type="date" id="arrival" min="${data.schedule[0].date}" required></label>
       <p>Leave ingredients blank if they are not in this shipment.</p>`}
    <div class="pair">${lines.map(line => {
      const s = stockById(line.ingredient_id)
      return `<label>${escape(s.name)} (${unitName(s.unit)})<input data-supply="${s.id}" inputmode="decimal"
        ${delivery ? 'required' : ''} value="${delivery ? line.expected_amount/factor(s.unit) : ''}"></label>`
    }).join('')}</div>`, delivery ? 'Confirm receipt' : 'Schedule delivery', () => {
      const amounts = all('[data-supply]').filter(input=>input.value.trim()).map(input => {
        const s = stockById(Number(input.dataset.supply))
        return {ingredient_id:s.id,[delivery ? 'received_amount' : 'expected_amount']:baseAmount(input.value,s.unit)}
      })
      if (!amounts.length) throw new Error('Enter at least one ingredient amount.')
      if (delivery) return save('deliveries/'+delivery.id+'/receive',{receipt_key:key,lines:amounts})
      return save('deliveries',{request_key:key, supplier_name:$('#supplier').value,expected_date:$('#arrival').value,lines:amounts})
    })
}

function renderMenu() {
  $('#menu').innerHTML = `<div class="heading"><div><h1>Recipes</h1><p>Ingredients and preparation time per dish</p></div>
    <button id="new-dish" class="primary">${icon('plus')}Add dish</button></div>
    <div class="recipe-grid">${data.dishes.map(dish => `<article class="card recipe">
      <div class="row"><h3>${escape(dish.name)}</h3><button aria-label="Edit ${escape(dish.name)}" class="icon" data-dish="${dish.id}">${icon('pencil')}</button></div>
      <p>${money(dish.price_paise)} · ${dish.time_units} time units</p>
      <div class="breakdown">${dish.recipe.map(part => {
        const row = stockById(part.ingredient_id)
        return `<div class="row"><span>${escape(row.name)}</span><span>${quantity(part.amount,row.unit)} · ${part.stage === 'prep' ? 'Prep' : 'Finish'}</span></div>`
      }).join('')}</div></article>`).join('')}</div>`
  $('#new-dish').onclick = () => recipeEditor()
  all('[data-dish]').forEach(button => button.onclick = () => recipeEditor(dishById(Number(button.dataset.dish))))
}

function recipeEditor(dish) {
  modal(dish ? 'Edit recipe' : 'New dish', `<label>Dish name<input id="dish-name" required maxlength="80" value="${escape(dish?.name || '')}"></label>
    <div class="pair">
    <label>Price (₹)<input id="price" required inputmode="decimal" value="${dish ? dish.price_paise / 100 : ''}"></label>
    <label>Time units<input id="cost" type="number" required min="1" max="10000" value="${dish?.time_units || 1}"></label></div>
    <div class="pair">
      <label>Booking notice (days)<input id="lead" type="number" required min="0" max="7" value="${dish?.lead_days || 0}"></label>
      <label>Advance prep (days before pickup)<input id="advance" type="number" required min="0" max="7" value="${dish?.advance_days || 0}"></label>
      <label>Minimum gap to finishing (days)<input id="lag" type="number" required min="0" max="7" value="${dish?.lag_days || 0}"></label>
      <label>Prep units (included in time units)<input id="prep-cost" type="number" required min="0" max="9999" value="${dish?.prep_units || 0}"></label>
    </div>
    <div><h3>Ingredients per dish</h3><div id="components"></div></div>
    <button type="button" class="link" id="part">${icon('plus')}Add ingredient to recipe</button>
    <p>Changes apply to new orders. Existing bookings keep their agreed recipe, time and price.</p>`,
    'Save recipe', async () => {
      const recipe = all('.component').map(row => {
        const item = stockById(Number(row.querySelector('select').value))
        const amount = baseAmount(row.querySelector('input').value,item.unit)
        return {ingredient_id:item.id,amount,stage:row.querySelector('.ingredient-stage').value}
      })
      if (!recipe.length) throw new Error('Add at least one ingredient.')
      await save(dish ? 'dishes/'+dish.id : 'dishes', {
        name:$('#dish-name').value,price_paise:scaled($('#price').value,2),
        time_units:Number($('#cost').value),recipe,version:dish?.version,
        lead_days:Number($('#lead').value), advance_days:Number($('#advance').value),
        lag_days:Number($('#lag').value), prep_units:Number($('#prep-cost').value)
      }, dish ? 'PUT' : 'POST')
    })
  function addPart(part) {
    const row = document.createElement('div')
    row.className = 'component'
    const stock = part ? stockById(part.ingredient_id) : data.inventory[0]
    if (!stock) return
    row.innerHTML = `<select aria-label="Ingredient" required>${data.inventory.map(item=>option(item.id,item.name,stock.id)).join('')}</select>
      <input aria-label="Amount" required inputmode="decimal" value="${part ? part.amount/factor(stock.unit) : ''}">
      <span>${unitName(stock.unit)}</span>
      <select class="ingredient-stage" aria-label="Production stage">
        ${option('finish','Finish',part?.stage || 'finish')}${option('prep','Prep',part?.stage)}</select>
      <button class="icon" type="button" aria-label="Remove ingredient">${icon('x')}</button>`
    row.querySelector('select').onchange = event => {
      row.querySelector('span').textContent = unitName(stockById(Number(event.target.value)).unit)
      row.querySelector('input').value = ''
    }
    row.querySelector('button').onclick = () => row.remove()
    $('#components').append(row)
  }
  if (dish) dish.recipe.forEach(addPart)
  else addPart()
  $('#part').onclick = () => addPart()
}

refresh().catch(showError)
