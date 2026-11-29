import numpy
from skimage import color, io, segmentation, filters
from skimage.util import img_as_float

def superpixels(img, n_segments, compactness):
    # slic (simple linear iterative clustering)
    labels = segmentation.slic(img, n_segments=n_segments,
                               compactness=compactness, start_label=0)
    shape = labels.shape

    # renumber
    # this might be redundant
    _, inv = numpy.unique(labels.ravel(), return_inverse=True)
    return inv.reshape(shape)

def node_colors(img, labels):
    """average colors of clusters"""

    # convert colors
    lab = color.rgb2lab(img) / numpy.array([100.0, 255.0, 255.0]) + numpy.array([0.0, 0.5, 0.5])

    n = labels.max() + 1
    flat = labels.ravel()

    # count chunk pixels
    counts = numpy.bincount(flat, minlength=n).astype(float)

    # channel sums per chunk
    sums = numpy.stack(
        [numpy.bincount(flat, weights=lab[..., channel].ravel(), minlength=n) for channel in range(3)],
        axis=1)

    # divide cluster totals by pixel count to get average
    return sums / counts[:, numpy.newaxis]

def build_affinity(labels, colors, color_influence):
    n = colors.shape[0]

    adjacent = numpy.zeros((n, n), dtype=bool)
    # horizontal and vertical pass to find adjacent labels
    for a, b in ((labels[:, :-1], labels[:, 1:]), (labels[:-1, :], labels[1:, :])):
        m = a != b
        adjacent[a[m], b[m]] = True
        adjacent[b[m], a[m]] = True

    adjacent_count = adjacent.astype(numpy.int32)
    edges = adjacent | ((adjacent_count @ adjacent_count) > 0)

    # edge labels
    border = numpy.unique(numpy.concatenate([labels[0], labels[-1],
                                       labels[:, 0], labels[:, -1]]))

    # every bordering labels will be set as edges
    edges[numpy.ix_(border, border)] = True

    # don't connect labels with themselfs
    numpy.fill_diagonal(edges, False)

    color_dist = numpy.linalg.norm(colors[:, None, :] - colors[None, :, :], axis=-1)

    return numpy.where(edges, numpy.exp(-color_dist / color_influence), 0.0)

def normalize(v):
    # play it safe and don't divide by zero
    # can't wait for max - min to be exactly -1e-12
    return (v - v.min()) / (v.max() - v.min() + 1e-12)

def saliency_gmbr(rgb, n_segments=200, compactness=10.0, propagation=0.99, color_influence=0.1):
    float_img = img_as_float(rgb)
    labels = superpixels(float_img, n_segments, compactness)
    colors = node_colors(float_img, labels)
    weights = build_affinity(labels, colors, color_influence)
    num_labels = weights.shape[0]

    connection_propagation = numpy.diag(weights.sum(axis=1)) - propagation * weights
    inverse = numpy.linalg.inv(connection_propagation)
    inverse_diagonal = numpy.diag(inverse).copy()

    def propagate(query):
        # compute how each query influences every superpixel
        propagated = inverse @ query

        # remove self contribution
        if query.ndim == 2:
            self_contribution = inverse_diagonal[:, None] * query
        else:
            self_contribution = inverse_diagonal * query

        return propagated - self_contribution

    side_labels = [
        numpy.unique(labels[0]),
        numpy.unique(labels[-1]),
        numpy.unique(labels[:, 0]),
        numpy.unique(labels[:, -1]),
    ]

    # we want all the from edges
    indicators = numpy.zeros((num_labels, 4))
    for side_index, ids in enumerate(side_labels):
        indicators[ids, side_index] = 1.0
    
    scores = propagate(indicators)
    background_saliency = numpy.ones(num_labels)
    for side_index in range(4):
        background_saliency *= 1.0 - normalize(scores[:, side_index])
    background_saliency = normalize(background_saliency)

    threshold = background_saliency[labels].mean()
    foreground_query = (background_saliency > threshold).astype(float)
    if foreground_query.sum() == 0:
        foreground_query = numpy.ones(num_labels)
    foreground_saliency = normalize(propagate(foreground_query))

    return foreground_saliency[labels]

def saliency_ft(rgb):
    # lightness g-r b-y
    lab = color.rgb2lab(img_as_float(rgb))
    mean = lab.reshape(-1, 3).mean(axis=0)

    blur = filters.gaussian(lab, sigma=1.1, channel_axis=-1, preserve_range=True)

    # difference blurred and mean color
    # basically how much the color differs against the surrounding ones
    distance = numpy.sqrt(((blur - mean) ** 2).sum(axis=-1))

    d_min, d_max = distance.min(), distance.max()

    # don't divide by 0 please
    if d_max == d_min:
        return numpy.zeros_like(distance)

    # normalize
    return (distance - d_min) / (d_max - d_min)