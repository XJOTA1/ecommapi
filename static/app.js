// static/app.js

// Elementos
const logsList = document.getElementById('logsList');
const detailPanel = document.getElementById('detailPanel');
const detailEmpty = document.getElementById('detailEmpty');
const detailTitle = document.getElementById('detailTitle');
const detailTableBody = document.getElementById('detailTableBody');
const productsTbody = document.getElementById('productsTbody');
const mailText = document.getElementById('mailText');
const barcodeImg = document.getElementById('barcodeImg');
const eanText = document.getElementById('eanText');

const searchInput = document.getElementById('searchInput');
const searchBtn = document.getElementById('searchBtn');

let cachedLogs = [];

// =================================================
// FUNCIÓN AUXILIAR: FORMATO DE MONEDA
// =================================================

function formatCurrency(number) {
    // Si el valor es nulo, indefinido o no es un número válido, devuelve un guion
    if (number === null || number === undefined || isNaN(Number(number))) {
        return '-';
    }
    
    // Usamos Intl.NumberFormat para un formato de moneda localizado.
    // 'es-AR' para pesos argentinos (punto como separador de miles, coma como decimal).
    // currency: 'ARS' (símbolo $).
    // minimumFractionDigits: 0 asegura que no se muestren decimales si son cero (ej. $ 2.139).
    return new Intl.NumberFormat('es-AR', {
        style: 'currency',
        currency: 'ARS',
        minimumFractionDigits: 0 
    }).format(Number(number));
}


// Cargar los últimos 50 logs
async function loadLogs() {
  try {
    const res = await fetch('/api/logs');
    const data = await res.json();
    cachedLogs = data.items || [];
    renderLogsList(cachedLogs);
  } catch (err) {
    console.error('Error cargando logs', err);
  }
}

function renderLogsList(items) {
  logsList.innerHTML = '';
  if (!items.length) {
    logsList.innerHTML = '<li>No hay logs recibidos aún.</li>';
    return;
  }
  items.forEach(item => {
    const li = document.createElement('li');
    li.className = 'log-item';
    li.onclick = () => openOrder(item.numero_orden);

    // Label izquierdo (Orden xxxx). Si no hay numero, mostrar 'Sin orden'
    const label = document.createElement('div');
    label.className = 'log-label';
    label.textContent = item.numero_orden ? `Orden ${item.numero_orden}` : 'Sin orden';

    const meta = document.createElement('div');
    meta.className = 'log-meta';
    const linea1 = document.createElement('div');
    linea1.textContent = item.cliente ? item.cliente : (item.id_pedido ? `Pedido ${item.id_pedido}` : 'Sin cliente');
    const linea2 = document.createElement('div');
    linea2.textContent = item.received_at + (item.mail ? ` • ${item.mail}` : '');
    linea2.style.fontSize = '12px';
    linea2.style.color = 'var(--gray-600)';

    meta.appendChild(linea1);
    meta.appendChild(linea2);

    li.appendChild(label);
    li.appendChild(meta);
    logsList.appendChild(li);
  });
}

// Abrir orden por numero (desde la lista o buscador)
async function openOrder(numero) {
  if (!numero) {
    alert('Ese registro no tiene Número de Orden.');
    return;
  }
  try {
    const res = await fetch(`/api/order/${numero}`);
    if (!res.ok) {
      alert('Orden no encontrada');
      return;
    }
    const data = await res.json();
    showDetail(data);
  } catch (err) {
    console.error(err);
    alert('Error al obtener detalle');
  }
}

function showDetail(data) {
  detailEmpty.style.display = 'none';
  detailPanel.style.display = 'block';
  detailTitle.textContent = `Orden ${data.numero_orden}`;

  // Formatear el monto total
  const formattedMonto = formatCurrency(data.monto_total);

  // Rellenar tabla de detalle
  const rows = [
    ['Cliente', data.cliente || '-'],
    ['Localidad', data.localidad || '-'],
    ['ID de Pedido', data.id_pedido || '-'],
    ['Monto Total', formattedMonto], // <-- CAMBIO APLICADO AQUÍ
    ['Fecha de Alta', data.fecha_alta || '-'],
    ['Fecha Promesa de Entrega', data.fecha_promesa || '-'],
  ];
  detailTableBody.innerHTML = '';
  rows.forEach(r => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td><strong>${r[0]}</strong></td><td>${r[1]}</td>`;
    detailTableBody.appendChild(tr);
  });

  // Mail y barcode (ahora QR)
  mailText.textContent = data.mail || '-';
  if (data.barcode_path) {
    barcodeImg.src = data.barcode_path;
    barcodeImg.style.display = 'block';
    eanText.textContent = data.ean13 || '';
  } else {
    barcodeImg.style.display = 'none';
    eanText.textContent = data.ean13 || '';
  }

  // Productos
  productsTbody.innerHTML = '';
  (data.productos || []).forEach(p => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${p.sku || '-'}</td><td>${p.nombre || '-'}</td>`;
    productsTbody.appendChild(tr);
  });
}

// Buscar por input
searchBtn.addEventListener('click', () => {
  const q = searchInput.value.trim();
  if (!q) return;
  openOrder(q);
});

// Cargar al inicio
loadLogs();

// Actualizar lista cada 10s (opcional)
setInterval(loadLogs, 10000);