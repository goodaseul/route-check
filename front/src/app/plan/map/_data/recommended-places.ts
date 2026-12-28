export type PlaceCardItem = {
  id: string;
  contentId: number;
  contentTypeId?: string;
  title: string;
  desc: string;
  imageSrc: string | null;
  lat?: number;
  lng?: number;
};
