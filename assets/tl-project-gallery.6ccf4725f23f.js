(() => {
  const rail = document.querySelector('.rd-slider');
  if (!rail) return;
  const items = Array.from(rail.children);
  const [back, next] = document.querySelectorAll('.rd-nav button');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const index = () => {
    const middle = rail.getBoundingClientRect().left + rail.clientWidth / 2;
    const distances = items.map(item => {
      const b = item.getBoundingClientRect();
      return Math.abs(b.left + b.width / 2 - middle);
    });
    return distances.indexOf(Math.min(...distances));
  };
  function show(i, animate) {
    const target = items[Math.max(0, Math.min(i, items.length - 1))];
    const b = target.getBoundingClientRect();
    rail.scrollTo({left: rail.scrollLeft + b.left - rail.getBoundingClientRect().left - (rail.clientWidth - b.width)/2, behavior: animate && !motion.matches ? 'smooth' : 'instant'});
  }
  function paint() {
    const i = index();
    back.disabled = i === 0;
    next.disabled = i === items.length - 1;
    items.forEach((item,k) => item.style.setProperty('--tilt', k < i ? '5deg' : k > i ? '-5deg' : '0deg'));
  }
  back.onclick = () => show(index()-1,true);
  next.onclick = () => show(index()+1,true);
  rail.addEventListener('keydown',event => {
    if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
    event.preventDefault();
    const i = Math.max(0,Math.min(items.length-1,event.key==='Home'?0:event.key==='End'?items.length-1:index()+(event.key==='ArrowRight'?1:-1)));
    items[i].querySelector('a').focus({preventScroll:true});
    show(i,true);
  });
  rail.addEventListener('scroll',paint,{passive:true});
  new ResizeObserver(paint).observe(rail);
  show(1,false);paint();
})();