import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { ThemeProvider } from '@mui/material';
import { lightTheme } from '@/theme';
import ChangeValue from './ChangeValue';

function renderWithTheme(ui: React.ReactElement) {
  return render(<ThemeProvider theme={lightTheme}>{ui}</ThemeProvider>);
}

describe('ChangeValue', () => {
  it('shows an up arrow and sign for positive change (not colour alone)', () => {
    renderWithTheme(<ChangeValue change={10} changePct={1.5} />);
    expect(screen.getByText(/▲/)).toBeInTheDocument();
    expect(screen.getByText(/\+1\.50%/)).toBeInTheDocument();
  });

  it('exposes an accessible label describing direction', () => {
    renderWithTheme(<ChangeValue changePct={-2} showValue={false} />);
    // aria-label includes "down" so screen readers get direction without colour
    expect(screen.getByLabelText(/down/)).toBeInTheDocument();
  });
});
