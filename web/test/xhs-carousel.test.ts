import assert from 'node:assert/strict';
import test from 'node:test';
import {
  clampSlideIndex,
  extractCarouselData,
  slideDownloadName,
  withCacheBust,
  type CarouselSlide,
} from '../src/lib/xhs-carousel.ts';
import type { PlatformAsset } from '../src/types/studio.ts';

const baseAsset: PlatformAsset = {
  script: {
    platform_label: '小红书',
    aspect_ratio: '3:4',
    resolution: '1080x1440',
    scheduled_time: '19:30',
    title: '衢州水亭门夜游',
    caption_body: '测试正文',
  },
  video_url: '',
  video_path: '',
  cover_url: '/files/output/demo/cover.png',
  action_plan: null,
  director_plan: null,
};

test('extracts valid carousel slides and zip url safely', () => {
  const slide: CarouselSlide = {
    index: 1,
    role: 'cover',
    label: '种草封面',
    title: '水亭门夜游',
    filename: 'slide_01_cover.png',
    url: '/files/output/demo/media/xiaohongshu/carousel/slide_01_cover.png',
  };
  const extended = {
    ...baseAsset,
    carousel_slides: [slide, { ...slide, url: '' }],
    carousel_zip_url: '/api/campaigns/demo/carousel.zip?platform=xiaohongshu',
  } as PlatformAsset;

  const extracted = extractCarouselData(extended);
  assert.equal(extracted.slides.length, 1);
  assert.equal(extracted.zipUrl, '/api/campaigns/demo/carousel.zip?platform=xiaohongshu');
  assert.deepEqual(extractCarouselData(undefined), { slides: [], zipUrl: '' });
});

test('wraps slide index cleanly on both ends', () => {
  assert.equal(clampSlideIndex(-1, 5), 4);
  assert.equal(clampSlideIndex(5, 5), 0);
  assert.equal(clampSlideIndex(2, 5), 2);
  assert.equal(clampSlideIndex(1, 0), 0);
});

test('formats download filenames and cache-busted urls', () => {
  const slide: CarouselSlide = {
    index: 2,
    role: 'route',
    label: '必逛动线',
    title: '水亭门',
    filename: 'slide_02_route.png',
    url: '/files/a.png',
  };
  assert.equal(slideDownloadName('2026_demo', slide), '2026_demo_xhs_02_必逛动线.png');
  assert.equal(withCacheBust('/files/a.png', 123), '/files/a.png?v=123');
  assert.equal(withCacheBust('/files/a.png?x=1', 123), '/files/a.png?x=1&v=123');
  assert.equal(withCacheBust('/files/a.png', 0), '/files/a.png');
});
