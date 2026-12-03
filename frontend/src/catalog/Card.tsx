import { useEffect, useRef, useState } from 'react';
import { Card as HeroCard } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { CardApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, renderChild, weightStyle } from './hints';
import { AccordionContext, StickyContext } from './layout';

/**
 * Hints: `accordion: true` (header Row toggles the body Column; starts open) and
 * `layout: "stickyHeader"` (sticks under the top bar; condensed once scrolled past its height).
 */
export const Card = createComponentImplementation(CardApi, (p) => {
  const { props, buildChild } = p;
  const { accordion, layout } = extensionsOf(p);
  const sticky = layout === 'stickyHeader';
  const [open, setOpen] = useState(true);
  const [condensed, setCondensed] = useState(false);
  const fullHeight = useRef(0);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!sticky) return;
    const onScroll = () => {
      if (!condensed && ref.current) fullHeight.current = ref.current.offsetHeight;
      // Expand again only near the top, so the height change can't make it flap.
      setCondensed((c) => (c ? window.scrollY > 16 : window.scrollY > fullHeight.current));
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, [sticky, condensed]);

  let body = props.child && renderChild(buildChild, props.child);
  if (accordion)
    body = (
      <AccordionContext.Provider
        value={{ open, toggle: () => setOpen((o) => !o), collapse: () => setOpen(false) }}
      >
        {body}
      </AccordionContext.Provider>
    );
  if (sticky) body = <StickyContext.Provider value={condensed}>{body}</StickyContext.Provider>;
  return (
    <HeroCard
      ref={ref}
      style={weightStyle(props.weight)}
      className={sticky ? `a2-sticky ${condensed ? 'a2-condensed' : ''}` : undefined}
    >
      <HeroCard.Content>{body}</HeroCard.Content>
    </HeroCard>
  );
});
