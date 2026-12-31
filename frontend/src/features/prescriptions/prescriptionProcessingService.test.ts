import { afterEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({ post: vi.fn(), get: vi.fn() }));
vi.mock('../../services/api', () => ({ api: apiMock }));

import { prescriptionProcessingService } from './prescriptionProcessingService';

describe('prescription processing API paths', () => {
  afterEach(() => { apiMock.post.mockReset(); apiMock.get.mockReset(); });

  it('posts OCR for the selected prescription ID', async () => {
    apiMock.post.mockResolvedValue({ data: { prescription_id: 'rx-123', extracted_text: 'Aspirin 81 mg', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false } });

    await prescriptionProcessingService.runOCR('rx-123');

    expect(apiMock.post).toHaveBeenCalledWith('/prescriptions/rx-123/ocr', undefined, {
      params: { mode: 'printed', language: 'eng+fra' },
    });
  });

  it('selects handwritten TrOCR explicitly for handwritten documents', async () => {
    apiMock.post.mockResolvedValue({ data: { prescription_id: 'rx-123', extracted_text: 'Text', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false } });

    await prescriptionProcessingService.runOCR('rx-123', 'handwritten', 'fra');

    expect(apiMock.post).toHaveBeenCalledWith('/prescriptions/rx-123/ocr', undefined, {
      params: { mode: 'handwritten', language: 'fra' },
    });
  });

  it('posts medicine extraction only to the selected prescription endpoint', async () => {
    apiMock.post.mockResolvedValue({ data: { prescription_id: 'rx-123', extraction_status: 'no_candidates', candidates: [], verified: false, review_notice: '' } });

    await prescriptionProcessingService.extractMedicines('rx-123');

    expect(apiMock.post).toHaveBeenCalledWith('/prescriptions/rx-123/medicine-extraction');
  });

  it('loads sourced information only for the selected catalogue medicine and prescription', async () => {
    const data = { medicine_id: 'med-7', status: 'not_found' };
    apiMock.get.mockResolvedValue({ data });

    await prescriptionProcessingService.getMedicineInformation('rx-123', 'med-7');

    expect(apiMock.get).toHaveBeenCalledWith('/prescriptions/rx-123/medicine-information/med-7');
  });
});
