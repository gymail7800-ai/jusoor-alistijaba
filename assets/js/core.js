function esc(s) {
      return String(s == null ? '' : s).replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
    }
    function normalizeWa(v) {
      let d = String(v || '').replace(/\D/g, '');
      if (d.startsWith('00967')) d = d.slice(5);
      else if (d.startsWith('967')) d = d.slice(3);
      if (d.startsWith('0')) d = d.slice(1);
      return d;
    }
    function buildWaUrl(num, text) {
      const n = normalizeWa(num);
      return n ? ('https://' + 'wa' + '.me/967' + n + '?text=' + encodeURIComponent(text || '')) : '#';
    }
