import { fn, userEvent, expect, within } from 'storybook/test'
import SpeciesCard from './SpeciesCard'

export default {
  title: 'Domain/SpeciesCard',
  component: SpeciesCard,
  // Decorators wrap every story in this file with extra markup.
  // This one constrains the card to a realistic grid-cell width so the
  // story reflects how the component actually appears in the app.
  decorators: [
    Story => (
      <div style={{ width: '240px' }}>
        <Story />
      </div>
    ),
  ],
}

export const Default = {
  args: {
    cropUrl: 'https://placehold.co/300x200',
    label: 'white-tailed deer',
    visitCount: 12,
    capturedAt: '2026-03-14T02:17:00',
    onClick: fn(),
  },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement)
    // clicking the card fires onClick
    await userEvent.click(canvas.getByRole('img'))
    await expect(args.onClick).toHaveBeenCalledOnce()
  },
}

export const SingleVisit = {
  args: {
    cropUrl: 'https://placehold.co/300x200',
    label: 'procyon lotor (northern raccoon)',
    visitCount: 1,
    capturedAt: '2026-03-14T02:17:00',
  },
}

export const Selected = {
  args: {
    cropUrl: 'https://placehold.co/300x200',
    label: 'white-tailed deer',
    visitCount: 12,
    capturedAt: '2026-03-14T02:17:00',
    selected: true,
  },
}

export const LongLabel = {
  args: {
    cropUrl: 'https://placehold.co/300x200',
    label: 'anatidae (family)',
    visitCount: 34,
    capturedAt: '2026-03-14T02:17:00',
  },
}
