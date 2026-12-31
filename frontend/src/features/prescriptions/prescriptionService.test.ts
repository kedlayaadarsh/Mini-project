import { afterEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock('../../services/api', () => ({ api: apiMock }));

import { prescriptionService } from './prescriptionService';

describe('prescription API service', () => {
  afterEach(() => apiMock.get.mockReset());

  it('uses the backend list endpoint and pagination parameters', async () => {
    apiMock.get.mockResolvedValue({ data: [] });

    await prescriptionService.list({ limit: 20, offset: 40 });

    expect(apiMock.get).toHaveBeenCalledWith('/prescriptions', { params: { limit: 20, offset: 40 } });
  });

  it('uses the backend detail endpoint with the prescription ID', async () => {
    apiMock.get.mockResolvedValue({ data: {} });

    await prescriptionService.getById('prescription/id');

    expect(apiMock.get).toHaveBeenCalledWith('/prescriptions/prescription%2Fid');
  });

  it('counts across backend pages using the supported limit and offset parameters', async () => {
    apiMock.get
      .mockResolvedValueOnce({ data: Array.from({ length: 100 }, (_, index) => ({ id: String(index) })) })
      .mockResolvedValueOnce({ data: [{ id: 'last' }] });

    const allPrescriptions = await prescriptionService.listAll();

    expect(allPrescriptions).toHaveLength(101);
    expect(apiMock.get).toHaveBeenNthCalledWith(1, '/prescriptions', { params: { limit: 100, offset: 0 } });
    expect(apiMock.get).toHaveBeenNthCalledWith(2, '/prescriptions', { params: { limit: 100, offset: 100 } });
  });
});
