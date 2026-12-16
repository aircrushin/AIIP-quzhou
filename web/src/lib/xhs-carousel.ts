import type { PlatformAsset } from '@/types/studio';

export interface CarouselSlide {
  index: number;
  role: string;
  label: string;
  title: string;
  filename: string;
  url: string;
  scene_ids?: string[];
}

export interface CarouselPayload {
  campaign_id: string;
  platform: string;
  slides: CarouselSlide[];
  zip_url: string;
}

type AssetWithCarousel = PlatformAsset & {
  carousel_slides?: CarouselSlide[];
  carousel_zip_url?: string;
};

export function extractCarouselData(asset: PlatformAsset | undefined): {
  slides: CarouselSlide[];
  zipUrl: string;
} {
  if (!asset) return { slides: [], zipUrl: '' };
  const extended = asset as AssetWithCarousel;
  const slides = Array.isArray(extended.carousel_slides)
    ? extended.carousel_slides.filter((item) => Boolean(item && item.url))
    : [];
  const zipUrl = typeof extended.carousel_zip_url === 'string' ? extended.carousel_zip_url : '';
  return { slides, zipUrl };
}

export function clampSlideIndex(index: number, total: number): number {
  if (total <= 0) return 0;
  if (index < 0) return total - 1;
  if (index >= total) return 0;
  return index;
}

export function slideDownloadName(campaignId: string, slide: CarouselSlide): string {
  const num = String(slide.index).padStart(2, '0');
  const label = (slide.label || slide.role || 'slide').replace(/[^\w一-鿿-]+/g, '');
  return `${campaignId}_xhs_${num}_${label || 'card'}.png`;
}

export function withCacheBust(url: string, version: number): string {
  if (!url || version <= 0) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}v=${version}`;
}
