import { Separator } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { DividerApi } from '@a2ui/web_core/catalogs/basic/v1';

export const Divider = createComponentImplementation(DividerApi, ({ props }) => (
  <Separator orientation={props.axis ?? 'horizontal'} />
));
