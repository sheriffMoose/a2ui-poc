import { Card as HeroCard } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { CardApi } from '@a2ui/web_core/catalogs/basic/v1';
import { renderChild, weightStyle } from './hints';

// The `layout` hint is ignored for now (Task 2 places the rail).
export const Card = createComponentImplementation(CardApi, ({ props, buildChild }) => (
  <HeroCard style={weightStyle(props.weight)}>
    <HeroCard.Content>{props.child && renderChild(buildChild, props.child)}</HeroCard.Content>
  </HeroCard>
));
